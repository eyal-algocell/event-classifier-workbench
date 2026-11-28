import { scaleLinear } from "d3-scale";
import { useEffect, useRef, useState } from "react";
import { ApiError } from "../../api/client";
import type { RankingRow } from "../../api/types";
import { bump } from "../../app/actions";
import { ErrorState, InlineProgress } from "../../app/states";
import { AxisBottom, AxisLeft } from "../../charts/Axis";
import { Frame } from "../../charts/Frame";
import { Line } from "../../charts/marks";
import { formatSig3 } from "../../format/format";
import { refreshSession, serialCommit, store, useStore } from "../../state/store";

export const MAX_FEATURES = 5;

export interface ModelSummary {
  id: string;
  name: string;
  family: string;
  features: string[];
  formula?: string;
  rule?: string;
  warnings: { key: string; text: string }[];
  validation: { auc: number | null };
}

// --- feature checklist -------------------------------------------------------------

export function FeatureSelector({ ranking, selected, onChange }: {
  ranking: RankingRow[]; selected: string[]; onChange: (f: string[]) => void;
}) {
  const usable = ranking.filter((r) => !r.excluded && r.auc_corrected !== null)
    .sort((a, b) => (b.auc_corrected ?? 0) - (a.auc_corrected ?? 0));
  const full = selected.length >= MAX_FEATURES;
  return (
    <div className="panel" data-testid="feature-selector" data-tour-id="feature-selector">
      <h2>Features ({selected.length} of at most {MAX_FEATURES})</h2>
      <ul className="plain-list">
        {usable.map((r) => {
          const on = selected.includes(r.feature);
          return (
            <li key={r.feature}>
              <label className="row">
                <input type="checkbox" data-testid={`pick-${r.feature}`} checked={on} disabled={!on && full}
                  onChange={() => onChange(on ? selected.filter((f) => f !== r.feature) : [...selected, r.feature])} />
                {r.feature} <span className="muted">AUC {formatSig3(r.auc_corrected ?? NaN)}</span>
              </label>
            </li>
          );
        })}
      </ul>
      {full && <p className="note warn" data-testid="max-features">A model may use at most {MAX_FEATURES} features; untick one to add another.</p>}
    </div>
  );
}

// --- L1 path and stepwise (spec §8.3) ---------------------------------------------------

interface PathPoint {
  C: number;
  features: string[];
  val_auc: number;
  val_pauc: number;
  over_limit: boolean;
}

export function L1Path({ candidates, onUse }: { candidates: string[]; onUse: (f: string[]) => void }) {
  const [path, setPath] = useState<PathPoint[] | null>(null);
  const [step, setStep] = useState(0);
  const [error, setError] = useState<ApiError | null>(null);
  const [stepwise, setStepwise] = useState<{ selected: string[]; stopped: string } | null>(null);
  const key = candidates.join("|");
  useEffect(() => {
    let live = true;
    store.latest("l1", () => store.api.post<{ path: PathPoint[] }>("/api/selection/l1", { features: candidates }))
      .then((r) => {
        if (live && r) {
          setPath(r.path);
          setStep(Math.floor(r.path.length / 2));
        }
      })
      .catch((e: unknown) => live && e instanceof ApiError && setError(e));
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- keyed on the candidate list
  }, [key]);
  if (error) return <ErrorState error={{ code: error.code, message: error.message, action: error.action }} />;
  if (!path) return <div className="panel"><InlineProgress label="Computing the L1 path" /></div>;
  const point = path[step];
  const byCount = new Map<number, PathPoint>();
  for (const p of path) if (!byCount.has(p.features.length)) byCount.set(p.features.length, p);
  const pts = [...byCount.entries()].sort((a, b) => a[0] - b[0]);
  return (
    <div className="panel" data-testid="l1-path">
      <h2>Which features enter (L1 path)</h2>
      <label className="row">
        Regularization
        <input type="range" min={0} max={path.length - 1} value={step} data-testid="l1-slider"
          aria-valuetext={`${point?.features.length ?? 0} features`} onChange={(e) => setStep(Number(e.target.value))} />
      </label>
      <p data-testid="l1-features">
        {point?.features.length ? point.features.join(", ") : "no feature yet"}
        {point?.over_limit && <span className="badge warn"> more than {MAX_FEATURES}</span>}
      </p>
      <div className="row">
        <button type="button" data-testid="l1-use" disabled={!point?.features.length || point.over_limit}
          onClick={() => point && onUse(point.features)}>Use these features</button>
        <button type="button" data-testid="stepwise-run" onClick={() => {
          void store.api.post<{ selected: string[]; stopped: string }>("/api/selection/stepwise", { features: candidates })
            .then(setStepwise).catch(() => undefined);
        }}>Forward stepwise</button>
        {stepwise && (
          <span data-testid="stepwise-result">
            Stepwise picks {stepwise.selected.join(", ") || "nothing"} ({stepwise.stopped}).{" "}
            <button type="button" className="link" onClick={() => onUse(stepwise.selected)}>Use</button>
          </span>
        )}
      </div>
      <Frame title="Validation AUC and pAUC by number of features" height={180} testId="l1-chart"
        table={{ columns: ["features", "AUC", "pAUC"], rows: pts.map(([n, p]) => [n, formatSig3(p.val_auc), formatSig3(p.val_pauc)]) }}>
        {({ width, height }) => {
          const x = scaleLinear().domain([0, Math.max(1, ...pts.map(([n]) => n))]).range([0, width]);
          const y = scaleLinear().domain([0.5, 1]).range([height, 0]);
          return (
            <>
              <AxisLeft scale={y} ticks={3} />
              <AxisBottom scale={x} height={height} ticks={Math.min(6, pts.length)} label="non-zero features" />
              <Line xs={pts.map(([n]) => n)} ys={pts.map(([, p]) => p.val_auc)} x={x} y={y} className="accent-line" />
              <Line xs={pts.map(([n]) => n)} ys={pts.map(([, p]) => p.val_pauc)} x={x} y={y} className="line-false" />
            </>
          );
        }}
      </Frame>
      <p className="muted">Blue: AUC; orange: pAUC (standardized), both on Validation.</p>
    </div>
  );
}

// --- model form ---------------------------------------------------------------------

type Family = "logistic" | "lda" | "tree" | "rulesearch";

export function ModelForm({ features }: { features: string[] }) {
  const mode = useStore((s) => s.mode);
  const [chosen, setFamily] = useState<Family>("logistic");
  // guided offers logistic and the depth-2 tree only; an expert family is kept for expert mode
  const family: Family = mode === "guided" && (chosen === "lda" || chosen === "rulesearch") ? "logistic" : chosen;
  const [C, setC] = useState("");
  const [l1, setL1] = useState("0");
  const [weights, setWeights] = useState(false);
  const [shrinkage, setShrinkage] = useState("auto");
  const [depth, setDepth] = useState(2);
  const [minLeaf, setMinLeaf] = useState(1);
  const [pairs, setPairs] = useState(false);
  const [squares, setSquares] = useState(false);
  const [indicators, setIndicators] = useState(false);
  const [transforms, setTransforms] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const families: [Family, string][] = mode === "expert"
    ? [["logistic", "Logistic regression"], ["lda", "LDA"], ["tree", "Decision tree"], ["rulesearch", "Two-feature rule search"]]
    : [["logistic", "Logistic regression"], ["tree", "Depth-2 tree"]];

  const settings = (): Record<string, unknown> => {
    if (family === "tree") return mode === "expert" ? { depth, min_leaf: minLeaf, ...(weights ? { class_weight: "balanced" } : {}) } : { depth: 2 };
    if (family === "lda") return { shrinkage: shrinkage === "auto" ? "auto" : Number(shrinkage) };
    if (mode !== "expert") return {};
    const pre: Record<string, unknown> = {};
    if (pairs) pre["pairs"] = "all";
    if (squares) pre["squares"] = true;
    if (indicators) pre["missing_indicator"] = true;
    const tf = Object.fromEntries(Object.entries(transforms).filter(([, v]) => v !== "identity").map(([f, v]) => [f, [v, {}]]));
    if (Object.keys(tf).length) pre["transforms"] = tf;
    return {
      ...(C.trim() ? { C: Number(C) } : {}),
      l1_ratio: Number(l1),
      ...(weights ? { class_weight: "balanced" } : {}),
      ...(Object.keys(pre).length ? { preprocess: pre } : {}),
    };
  };
  const fit = async () => {
    setBusy("Fitting the model");
    setError(null);
    try {
      await serialCommit((revision) => store.api.post("/api/model/fit", { family, features, settings: settings(), revision }));
      await refreshSession();
      bump();
    } catch (e) {
      if (e instanceof ApiError) setError(e);
    } finally {
      setBusy(null);
    }
  };
  return (
    <div className="panel stack" data-testid="model-form">
      <h2>Model</h2>
      <div className="row" role="radiogroup" aria-label="Model family">
        {families.map(([id, label]) => (
          <label key={id} className="switch">
            <input type="radio" name="family" data-testid={`family-${id}`} checked={family === id} onChange={() => setFamily(id)} />
            {label}
          </label>
        ))}
      </div>
      {mode === "expert" && family === "logistic" && (
        <div className="stack" data-testid="lr-settings">
          <div className="row">
            <label>Penalty mix (0 = L2, 1 = L1) <input type="text" size={4} data-testid="lr-l1" value={l1} onChange={(e) => setL1(e.target.value)} /></label>
            <label>C (blank: tuned on Validation) <input type="text" size={6} data-testid="lr-C" value={C} onChange={(e) => setC(e.target.value)} /></label>
            <label className="switch"><input type="checkbox" data-testid="lr-weights" checked={weights} onChange={(e) => setWeights(e.target.checked)} /> Balanced class weights</label>
          </div>
          <div className="row">
            <label className="switch"><input type="checkbox" data-testid="lr-pairs" checked={pairs} onChange={(e) => setPairs(e.target.checked)} /> Pairwise interactions</label>
            <label className="switch"><input type="checkbox" data-testid="lr-squares" checked={squares} onChange={(e) => setSquares(e.target.checked)} /> Squares</label>
            <label className="switch"><input type="checkbox" data-testid="lr-indicators" checked={indicators} onChange={(e) => setIndicators(e.target.checked)} /> Missing indicators</label>
          </div>
          <div className="row" data-testid="lr-transforms">
            {features.map((f) => (
              <label key={f}>{f}{" "}
                <select aria-label={`Transform for ${f}`} value={transforms[f] ?? "identity"}
                  onChange={(e) => setTransforms({ ...transforms, [f]: e.target.value })}>
                  <option value="identity">as is</option>
                  <option value="log">log</option>
                  <option value="signed_sqrt">signed √</option>
                  <option value="clip">clip 1–99%</option>
                </select>
              </label>
            ))}
          </div>
        </div>
      )}
      {mode === "expert" && family === "lda" && (
        <label data-testid="lda-settings">Shrinkage (auto or 0–1) <input type="text" size={5} value={shrinkage} onChange={(e) => setShrinkage(e.target.value)} /></label>
      )}
      {mode === "expert" && family === "tree" && (
        <div className="row" data-testid="tree-settings">
          <label>Depth <select data-testid="tree-depth" value={depth} onChange={(e) => setDepth(Number(e.target.value))}>
            {[1, 2, 3, 4].map((d) => <option key={d} value={d}>{d}</option>)}</select></label>
          <label>Minimum leaf <input type="number" min={1} size={4} value={minLeaf} onChange={(e) => setMinLeaf(Math.max(1, Number(e.target.value)))} /></label>
          <label className="switch"><input type="checkbox" checked={weights} onChange={(e) => setWeights(e.target.checked)} /> Balanced class weights</label>
        </div>
      )}
      {family === "rulesearch" ? (
        <RuleSearch features={features} />
      ) : (
        <div className="row">
          <button type="button" className="primary" data-testid="fit-model" data-tour-id="fit-model" disabled={!features.length || Boolean(busy)} onClick={() => void fit()}>
            Fit on Train
          </button>
          {busy && <InlineProgress label={busy} />}
        </div>
      )}
      {error && <ErrorState error={{ code: error.code, message: error.message, action: error.action }} />}
    </div>
  );
}

interface Candidate {
  rule: string;
  score: number;
  validation: Record<string, number> | null;
}

function RuleSearch({ features }: { features: string[] }) {
  const [scope, setScope] = useState<"pair" | "all">("all");
  const [task, setTask] = useState<{ task_id: string; status: string; progress: number; result?: { candidates: Candidate[]; pairs_evaluated: number } } | null>(null);
  const timer = useRef<number | null>(null);
  useEffect(() => () => {
    if (timer.current !== null) window.clearTimeout(timer.current);
  }, []);
  const poll = (id: string) => {
    timer.current = window.setTimeout(() => {
      void store.api.get<typeof task>(`/api/tasks/${id}`).then((t) => {
        setTask(t);
        if (t && (t.status === "queued" || t.status === "running")) poll(id);
      });
    }, 150);
  };
  const start = async () => {
    const body = scope === "pair" ? { features: features.slice(0, 2) } : {};
    const t = await store.api.post<{ task_id: string; status: string }>("/api/rule-search", body);
    setTask({ ...t, progress: 0 });
    poll(t.task_id);
  };
  const add = async (c: Candidate) => {
    const used = features.filter((f) => c.rule.includes(f));
    await serialCommit((revision) => store.api.post("/api/model/fit", { family: "rules", features: used.length ? used : features, settings: { rule: c.rule }, revision }));
    await refreshSession();
    bump();
  };
  const running = task && (task.status === "queued" || task.status === "running");
  return (
    <div className="stack" data-testid="rule-search">
      <div className="row">
        <label className="switch"><input type="radio" name="scope" checked={scope === "pair"} onChange={() => setScope("pair")} /> The first two selected features</label>
        <label className="switch"><input type="radio" name="scope" checked={scope === "all"} onChange={() => setScope("all")} /> All pairs</label>
        <button type="button" className="primary" data-testid="rule-search-run" disabled={Boolean(running)} onClick={() => void start()}>Search</button>
        {running && <InlineProgress label="Searching pairs" value={task?.progress ?? 0}
          onCancel={() => void store.api.del(`/api/tasks/${task?.task_id}`)} />}
        {task?.status === "cancelled" && <span className="muted" data-testid="rule-search-cancelled">Search cancelled.</span>}
      </div>
      {task?.result && (
        <ol data-testid="rule-candidates">
          {task.result.candidates.slice(0, 5).map((c) => (
            <li key={c.rule}>
              <code>{c.rule}</code>{" "}
              <button type="button" className="link" data-testid="add-rule" onClick={() => void add(c)}>Add as model</button>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

export function ModelList({ models }: { models: ModelSummary[] }) {
  if (!models.length) return <p className="muted" data-testid="model-list-empty">No model yet: choose features and fit one.</p>;
  return (
    <div className="panel" data-testid="model-list" data-tour-id="model-list">
      <h2>Fitted models</h2>
      <ul className="plain-list stack">
        {models.map((m) => (
          <li key={m.id} data-testid={`model-${m.id}`}>
            <strong>{m.id}</strong>{m.name !== m.id ? ` ${m.name}` : ""} <span className="muted">({m.family}, Validation AUC {formatSig3(m.validation.auc ?? NaN)})</span>
            <div><code data-testid={`model-${m.id}-text`}>{m.formula ?? m.rule}</code></div>
            {m.warnings.map((w) => <span key={w.key} className="badge warn">{w.text}</span>)}
          </li>
        ))}
      </ul>
    </div>
  );
}
