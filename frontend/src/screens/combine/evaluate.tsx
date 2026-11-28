import { scaleLinear } from "d3-scale";
import { useState } from "react";
import { ApiError } from "../../api/client";
import type { MetricCard, Packed } from "../../api/types";
import { bump } from "../../app/actions";
import { ErrorState, InlineProgress } from "../../app/states";
import { AxisBottom, AxisLeft } from "../../charts/Axis";
import { Frame } from "../../charts/Frame";
import { Line } from "../../charts/marks";
import { unpack } from "../../charts/packed";
import { InfoIcon } from "../../drawer/InfoIcon";
import { useWarnings } from "../../drawer/warnings";
import { formatCi, formatRate, formatSig3 } from "../../format/format";
import { refreshSession, serialCommit, store, useStore } from "../../state/store";
import { useApi } from "../../state/useApi";
import type { ModelSummary } from "./setup";

export interface ComparisonRow {
  name: string;
  role: "baseline" | "model";
  n_features: number;
  auc: number | null;
  auc_ci: [number, number] | null;
  pauc: number | null;
  tpr_at_target_fpr?: number | null;
  tpr?: number | null;
  delta: number | null;
  p_auc: number | null;
  delta_tpr?: number | null;
  delta_tpr_ci?: [number, number] | null;
  p_tpr?: number | null;
}

export interface Comparison {
  baseline: string;
  rows: ComparisonRow[];
  verdict: string | null;
  part: string;
  target_fpr: number;
  roc: Record<string, { fpr: Packed; tpr: Packed }>;
}

const p = (v: number | null | undefined) => (v === null || v === undefined ? "—" : v < 0.001 ? "<0.001" : v.toFixed(3));
const CURVE_CLASSES = ["accent-line", "line-false", "line-true", "curve-4", "curve-5", "curve-6"];

export function ComparisonPanel({ comparison }: { comparison: Comparison }) {
  const mode = useStore((s) => s.mode);
  const rows = comparison.rows;
  return (
    <div className="panel stack" data-testid="comparison" data-tour-id="comparison">
      <div className="row">
        <h2>Comparison</h2>
        <span className="badge">{comparison.part}</span>
      </div>
      <p className="verdict" data-testid="verdict">{comparison.verdict ?? "Fit a model to compare it with the best single feature."}</p>
      <table data-testid="comparison-table">
        <thead>
          <tr>
            <th>Configuration</th>
            <th className="num">AUC [95% CI] <InfoIcon metric="auc" label="AUC" /></th>
            <th className="num">pAUC <InfoIcon metric="partial_auc" label="pAUC" /></th>
            <th className="num">TPR at FPR {formatRate(comparison.target_fpr, "guided")} <InfoIcon metric="tpr" label="TPR" /></th>
            <th className="num">Δ TPR [95% CI]</th>
            {mode === "expert" && <th className="num">paired p (AUC)</th>}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.name} data-testid={`cmp-${r.name.split(" ")[0]}`}>
              <td>{r.name}{r.role === "baseline" ? " (best single feature)" : ""}</td>
              <td className="num">{r.auc === null ? "—" : `${formatSig3(r.auc)} ${r.auc_ci ? formatCi(r.auc_ci[0], r.auc_ci[1], "expert") : ""}`}</td>
              <td className="num">{r.pauc === null ? "—" : formatSig3(r.pauc)}</td>
              <td className="num">{formatRate(r.tpr_at_target_fpr ?? r.tpr ?? null, mode)}</td>
              <td className="num">{r.delta_tpr === null || r.delta_tpr === undefined ? "—" : `${formatRate(r.delta_tpr, mode)} ${r.delta_tpr_ci ? formatCi(r.delta_tpr_ci[0], r.delta_tpr_ci[1], mode) : ""}`}</td>
              {mode === "expert" && <td className="num">{p(r.p_auc)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
      <Frame title="Validation ROC curves" square maxSize={420} testId="comparison-roc"
        table={{ columns: ["configuration", "AUC"], rows: rows.map((r) => [r.name, r.auc === null ? "—" : formatSig3(r.auc)]) }}>
        {({ width, height }) => {
          const x = scaleLinear().domain([0, 1]).range([0, width]);
          const y = scaleLinear().domain([0, 1]).range([height, 0]);
          return (
            <>
              <AxisLeft scale={y} label="TPR" />
              <AxisBottom scale={x} height={height} label="FPR" />
              <line className="chance" x1={0} y1={height} x2={width} y2={0} />
              {Object.entries(comparison.roc).map(([name, c], i) => (
                <Line key={name} xs={unpack(c.fpr)} ys={unpack(c.tpr)} x={x} y={y}
                  className={CURVE_CLASSES[i % CURVE_CLASSES.length] ?? "accent-line"} testId={`curve-${i}`} />
              ))}
            </>
          );
        }}
      </Frame>
      <ul className="plain-list row chart-legend">
        {Object.keys(comparison.roc).map((name, i) => (
          <li key={name}><span className={`legend-swatch ${CURVE_CLASSES[i % CURVE_CLASSES.length]}`} aria-hidden="true" /> {name}</li>
        ))}
      </ul>
    </div>
  );
}

interface LogEntry {
  n: number;
  timestamp: string;
  config_name: string;
  split_version: number;
  results: { metrics: MetricCard[]; auc?: number | null; warnings?: string[]; target: Record<string, string> };
}

export function TestGate({ models, feature }: { models: ModelSummary[]; feature: string | null }) {
  const mode = useStore((s) => s.mode);
  const log = useApi<{ entries: LogEntry[] }>("test-log", () => store.api.get("/api/test-log"), []);
  const [asking, setAsking] = useState(false);
  const [name, setName] = useState("");
  const [target, setTarget] = useState<string>(models[models.length - 1]?.id ?? (feature ? `feature:${feature}` : ""));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [warning, setWarning] = useState<string | null>(null);
  const entries = log.data?.entries ?? [];
  const count = entries.length;
  useWarnings("test-gate", count > 0 ? [{ key: "test_reused", about: "Test set",
    text: "Repeated test evaluations bias the result. Use validation to compare options." }] : []);
  const evaluate = async () => {
    if (!name.trim()) return;
    setBusy(true);
    setError(null);
    const t = target.startsWith("feature:") ? { feature: target.slice(8) } : { model: target };
    try {
      const r = await serialCommit((revision) =>
        store.api.post<{ warning: string | null }>("/api/model/evaluate", { config_name: name, target: t, revision }));
      setWarning(r.warning);
      setAsking(false);
      setName("");
      await refreshSession();
      bump();
    } catch (e) {
      if (e instanceof ApiError) setError(e);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="panel stack" data-testid="test-gate" data-tour-id="test-gate">
      <h2>Test set</h2>
      <p className="muted">Test is opened once, for the configuration you would deploy. Every evaluation is logged with its name, time and split version.</p>
      <div className="row">
        <label>Configuration{" "}
          <select data-testid="test-target" value={target} onChange={(e) => setTarget(e.target.value)}>
            {models.map((m) => <option key={m.id} value={m.id}>{m.id}{m.name !== m.id ? ` ${m.name}` : ""} ({m.family})</option>)}
            {feature && <option value={`feature:${feature}`}>Single feature: {feature}</option>}
          </select>
        </label>
        <button type="button" className={count ? "" : "primary"} data-testid="evaluate-test" data-tour-id="evaluate-test" disabled={!target || busy}
          onClick={() => setAsking(true)}>
          Evaluate on test{count ? ` (${count})` : ""}
        </button>
      </div>
      {(warning || count > 0) && (
        <p className="note warn" data-testid="repeat-warning" data-tour-id="repeat-warning">
          {warning ?? "Repeated test evaluations bias the result. Use validation to compare options."}
        </p>
      )}
      {asking && (
        <div className="row" data-testid="config-name-form">
          <label htmlFor="config-name">Name this configuration</label>
          <input id="config-name" type="text" data-testid="config-name" data-tour-id="config-name" value={name} autoFocus onChange={(e) => setName(e.target.value)} />
          <button type="button" className="primary" data-testid="config-name-ok" data-tour-id="config-name-ok" disabled={!name.trim() || busy} onClick={() => void evaluate()}>
            Evaluate
          </button>
          <button type="button" onClick={() => setAsking(false)}>Cancel</button>
          {busy && <InlineProgress label="Evaluating on Test" />}
        </div>
      )}
      {error && <ErrorState error={{ code: error.code, message: error.message, action: error.action }} />}
      {entries.length > 0 && (
        <table data-testid="test-log" data-tour-id="test-log">
          <caption className="visually-hidden">Test evaluations</caption>
          <thead><tr><th>#</th><th>Configuration</th><th>Split</th><th className="num">TPR</th><th className="num">FPR</th><th className="num">AUC</th><th>When</th></tr></thead>
          <tbody>
            {entries.map((e) => {
              const m = new Map(e.results.metrics.map((c) => [c.key, c]));
              return (
                <tr key={e.n} data-testid={`test-log-${e.n}`}>
                  <td>{e.n}</td>
                  <td>{e.config_name}</td>
                  <td>v{e.split_version}</td>
                  <td className="num">{formatRate(m.get("tpr")?.value ?? null, mode)}</td>
                  <td className="num">{formatRate(m.get("fpr")?.value ?? null, mode)}</td>
                  <td className="num">{e.results.auc === undefined || e.results.auc === null ? "—" : formatSig3(e.results.auc)}</td>
                  <td>{new Date(e.timestamp).toLocaleString()}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </div>
  );
}

export function RoundingPanel({ model }: { model: ModelSummary }) {
  const mode = useStore((s) => s.mode);
  const [digits, setDigits] = useState(3);
  const r = useApi<{ formula: string; changes: Record<string, { before: number; after: number; delta: number }>; threshold_crossed: boolean }>(
    "rounding", () => store.api.get(`/api/model/${model.id}/rounding`, { digits }), [model.id, digits]);
  return (
    <div className="panel stack" data-testid="rounding">
      <div className="row">
        <h2>Rounded coefficients ({model.id})</h2>
        <label>Significant digits{" "}
          <select data-testid="rounding-digits" value={digits} onChange={(e) => setDigits(Number(e.target.value))}>
            {[1, 2, 3, 4, 5, 6].map((d) => <option key={d} value={d}>{d}</option>)}
          </select>
        </label>
      </div>
      {r.error && <ErrorState error={r.error} onRetry={r.reload} />}
      {r.data && (
        <>
          <code data-testid="rounded-formula">{r.data.formula}</code>
          <table data-testid="rounding-changes">
            <thead><tr><th>Metric (Validation)</th><th className="num">Exact</th><th className="num">Rounded</th><th className="num">Change</th></tr></thead>
            <tbody>
              {Object.entries(r.data.changes).map(([k, c]) => (
                <tr key={k}><td>{k}</td><td className="num">{formatRate(c.before, mode)}</td><td className="num">{formatRate(c.after, mode)}</td><td className="num">{formatSig3(c.delta)}</td></tr>
              ))}
            </tbody>
          </table>
          {r.data.threshold_crossed && <p className="note warn" data-testid="rounding-crossed">Rounding moves some Validation events to the other side of the threshold.</p>}
        </>
      )}
    </div>
  );
}

export function ModelExport({ model }: { model: ModelSummary }) {
  return (
    <div className="row" data-testid="model-export">
      <span>Export {model.id}:</span>
      <a href={`/api/model/${model.id}/export?format=json`} download={`ecw_${model.id}.json`} data-testid="export-json">JSON definition</a>
      <a href={`/api/model/${model.id}/export?format=python`} download={`ecw_${model.id}.py`} data-testid="export-python">Python function</a>
    </div>
  );
}
