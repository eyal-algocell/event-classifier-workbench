import { useState } from "react";
import { ApiError } from "../api/client";
import type { DatasetResponse, Finding, Mapping } from "../api/types";
import { bump, go } from "../app/actions";
import { ErrorState, InlineProgress } from "../app/states";
import { formatCount } from "../format/format";
import type { SessionSummary } from "../api/types";
import { refreshSession, serialCommit, store, useStore } from "../state/store";
import { DropZone } from "./load/DropZone";

const ROLES = ["label", "feature", "group", "time", "metadata", "ignore"] as const;

export function confirmedKey(sessionId: string): string {
  return `ecw.mapping-confirmed.${sessionId}`;
}

export function LoadMap() {
  const dataset = useStore((s) => s.dataset);
  const mode = useStore((s) => s.mode);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  // acknowledged warnings are logged with the session (so they survive a reload and the
  // walkthrough can see them); the local set shows a tick at once
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const logged = useStore((s) => s.session?.acknowledged);
  const acked = new Set([
    ...ticked,
    ...(logged ?? []).filter((w) => w.step === "load").map((w) => `${w.key}:${w.about}`),
  ]);
  const [retry, setRetry] = useState<(() => void) | null>(null);

  if (!dataset) {
    return (
      <section className="stack" data-testid="screen-load">
        <h1>Load and map</h1>
        <DropZone />
      </section>
    );
  }

  const apply = async (fn: () => Promise<DatasetResponse>, label: string) => {
    setBusy(label);
    setError(null);
    try {
      const d = await fn();
      store.set({ dataset: d });
      await refreshSession();
      bump();
      store.set({ dataset: d });
    } catch (e) {
      if (e instanceof ApiError) {
        setError(e);
        setRetry(() => () => void apply(fn, label)); // the same change, with a fresh revision
      }
    } finally {
      setBusy(null);
    }
  };
  // Queued behind any other session write, each with the revision current when it is sent.
  const putMapping = (m: Mapping) =>
    apply(() => serialCommit((revision) => store.api.put<DatasetResponse>("/api/mapping", { revision, mapping: m })), "Checking the mapping");
  const putHandling = (h: Record<string, unknown>) =>
    apply(() => serialCommit((revision) => store.api.put<DatasetResponse>("/api/handling", { revision, handling: h })), "Applying the choice");

  if (dataset.needs_sheet) {
    return (
      <section className="stack" data-testid="screen-load">
        <h1>Choose a sheet</h1>
        <p>This workbook has several sheets. Which one holds the events?</p>
        <div className="row" data-testid="sheet-picker">
          {(dataset.sheets ?? []).map((s) => (
            <button key={s} type="button" data-testid={`sheet-${s}`}
              onClick={() => void apply(() => store.api.post<DatasetResponse>("/api/dataset/sheet", { sheet: s }), "Reading the sheet")}>
              {s}
            </button>
          ))}
        </div>
        {busy && <InlineProgress label={busy} />}
      </section>
    );
  }

  const findings = dataset.findings ?? [];
  const errors = findings.filter((f) => f.severity === "error");
  const warnings = findings.filter((f) => f.severity === "warning");
  const unreadable = !dataset.mapping;
  const allAcked = mode === "expert" || warnings.every((w) => acked.has(findingKey(w)));
  const canConfirm = Boolean(dataset.analysis_allowed) && errors.length === 0 && allAcked && !busy;
  const m = dataset.mapping;
  const counts = dataset.label_counts ?? {};

  const confirm = () => {
    try {
      globalThis.localStorage?.setItem(confirmedKey(dataset.session_id), "1");
    } catch {
      /* storage may be unavailable */
    }
    go("profile");
  };

  return (
    <section className="stack" data-testid="screen-load" aria-labelledby="load-title">
      <div className="row">
        <h1 id="load-title">Load and map: {dataset.dataset.original_name}</h1>
        <button type="button" className="link" data-testid="load-other" onClick={() => store.set({ dataset: null })}>
          Load another file
        </button>
      </div>
      {busy && <InlineProgress label={busy} />}
      {error && <ErrorState error={{ code: error.code, message: error.message, action: error.action }} onRetry={retry ?? undefined} />}
      {unreadable && errors.map((f) => (
        <ErrorState key={findingKey(f)} error={{ code: f.rule, message: f.message, action: String(f.details["action"] ?? "Check the file and load it again.") }} />
      ))}

      {!unreadable && (
        <>
          <Findings findings={findings} mode={mode} acked={acked}
            onAck={(f) => {
              setTicked(new Set([...ticked, findingKey(f)]));
              void serialCommit((revision) => store.api.post<SessionSummary>("/api/warnings/ack",
                { key: f.rule, about: f.columns.join(","), step: "load", revision }))
                .then((session) => store.set({ session }))
                .catch((e: unknown) => {
                  // not logged: untick, and say why, so it can be ticked again
                  setTicked((t) => new Set([...t].filter((x) => x !== findingKey(f))));
                  if (e instanceof ApiError) setError(e);
                });
            }} counts={counts} label={m?.label ?? null} />
          {/* a change is built from the mapping on screen: no second edit until the first is in */}
          <fieldset className="plain-fieldset" disabled={Boolean(busy)} aria-busy={Boolean(busy)}>
            {m && <MappingTable mapping={m} counts={counts} onChange={(x) => void putMapping(x)} />}
            {m && dataset.handling_summary && dataset.handling_summary.length > 0 && (
              <HandlingChoices summary={dataset.handling_summary} handling={dataset.handling ?? {}}
                onChange={(h) => void putHandling(h)} />
            )}
          </fieldset>
          <div className="row">
            <button type="button" className="primary" data-testid="confirm-mapping" data-tour-id="confirm-mapping" disabled={!canConfirm} onClick={confirm}>
              Confirm mapping
            </button>
            {!canConfirm && !busy && (
              <span className="muted" data-testid="confirm-reason">
                {errors.length > 0 ? "Fix the errors above first." : !allAcked ? "Acknowledge each warning first." : ""}
              </span>
            )}
          </div>
          <Preview preview={dataset.preview} />
        </>
      )}
    </section>
  );
}

const findingKey = (f: Finding) => `${f.rule}:${f.columns.join(",")}`;

function Findings({ findings, mode, acked, onAck, counts, label }: {
  findings: Finding[]; mode: string; acked: Set<string>; onAck: (f: Finding) => void; counts: Record<string, number>; label: string | null;
}) {
  if (!findings.length) return <p className="note ok" data-testid="findings-none">No problems found in this file.</p>;
  return (
    <div className="panel" data-testid="findings" data-tour-id="load-findings">
      <h2>Checks</h2>
      <ul className="plain-list stack">
        {findings.map((f) => {
          const k = findingKey(f);
          return (
            <li key={k} className={`note ${f.severity === "error" ? "error" : f.severity === "warning" ? "warn" : ""}`}
              data-testid={`finding-${f.rule}`}>
              <span className="badge">{f.severity === "error" ? "Error" : f.severity === "warning" ? "Warning" : "Note"} {f.rule}</span>{" "}
              <span>{f.message}</span>
              {f.rows > 0 && <span className="muted"> ({formatCount(f.rows)} rows)</span>}
              {f.severity === "error" && label && Object.keys(counts).length > 2 && (
                <ul data-testid="label-values">
                  {Object.entries(counts).map(([v, c]) => <li key={v}>{v}: {formatCount(c)}</li>)}
                </ul>
              )}
              {f.severity === "warning" && mode === "guided" && (
                <label className="row ack">
                  <input type="checkbox" data-testid={`ack-${f.rule}`} data-tour-id={`ack-${f.rule}`} checked={acked.has(k)}
                    disabled={acked.has(k)} onChange={() => onAck(f)} />
                  I understand
                </label>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function MappingTable({ mapping, counts, onChange }: { mapping: Mapping; counts: Record<string, number>; onChange: (m: Mapping) => void }) {
  const setRole = (col: string, role: string) => {
    const roles = { ...mapping.roles, [col]: role };
    let label = mapping.label;
    if (role === "label") {
      if (label && label !== col) roles[label] = "ignore";
      label = col;
    } else if (label === col) label = null;
    onChange({ ...mapping, roles, label, ...(label === mapping.label ? {} : { positive: null, negative: null }) });
  };
  const swap = () => onChange({ ...mapping, positive: mapping.negative, negative: mapping.positive, needs_confirmation: false });
  const pos = mapping.positive ? counts[mapping.positive] ?? 0 : null;
  const neg = mapping.negative ? counts[mapping.negative] ?? 0 : null;
  return (
    <div className="panel" data-testid="mapping-table" data-tour-id="mapping">
      <h2>Columns</h2>
      {mapping.label && (
        <div className="row" data-testid="class-counts">
          <span>Label <strong>{mapping.label}</strong>: true events are <strong data-testid="positive-value">{mapping.positive ?? "—"}</strong></span>
          <span data-testid="count-true" className="badge">True {formatCount(pos)}</span>
          <span data-testid="count-false" className="badge">False {formatCount(neg)}</span>
          <button type="button" data-testid="swap-positive" disabled={!mapping.negative} onClick={swap}>
            Swap true and false
          </button>
        </div>
      )}
      <table>
        <thead><tr><th>Column</th><th>Role</th></tr></thead>
        <tbody>
          {Object.entries(mapping.roles).map(([col, role]) => (
            <tr key={col}>
              <td>{col}</td>
              <td>
                <select aria-label={`Role of ${col}`} data-testid={`role-${col}`} value={role}
                  onChange={(e) => setRole(col, e.target.value)}>
                  {ROLES.map((r) => <option key={r} value={r}>{r}</option>)}
                </select>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

interface HandlingRow {
  feature: string;
  missing: { policy: string; cells: number };
  infinite: { policy: string; cells: number };
  sentinel: { value: number; cells: number; treated_as_missing: boolean } | null;
}

function HandlingChoices({ summary, handling, onChange }: {
  summary: HandlingRow[]; handling: Record<string, unknown>; onChange: (h: Record<string, unknown>) => void;
}) {
  const rows = summary.filter((r) => r.missing.cells > 0 || r.infinite.cells > 0 || r.sentinel);
  if (!rows.length) return null;
  const get = (k: string) => ({ ...((handling[k] as Record<string, unknown> | undefined) ?? {}) });
  const set = (k: string, feature: string, v: unknown) => onChange({ ...handling, [k]: { ...get(k), [feature]: v } });
  return (
    <div className="panel" data-testid="handling">
      <h2>Missing, infinite and placeholder values</h2>
      <table>
        <thead>
          <tr><th>Feature</th><th>Missing (V5)</th><th>Infinite (V6)</th><th>Placeholder value (V7)</th></tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.feature} data-testid={`handling-${r.feature}`}>
              <td>{r.feature}</td>
              <td>
                {r.missing.cells > 0 ? (
                  <>
                    <select aria-label={`Missing values in ${r.feature}`} data-testid={`missing-${r.feature}`}
                      value={r.missing.policy} onChange={(e) => set("missing", r.feature, e.target.value)}>
                      <option value="exclude">exclude from this feature</option>
                      <option value="impute_median">fill with the median</option>
                      <option value="drop_row">drop the rows</option>
                    </select>{" "}
                    <span className="muted" data-testid={`missing-cells-${r.feature}`}>{formatCount(r.missing.cells)} cells</span>
                  </>
                ) : "—"}
              </td>
              <td>
                {r.infinite.cells > 0 ? (
                  <>
                    <select aria-label={`Infinite values in ${r.feature}`} data-testid={`infinite-${r.feature}`}
                      value={r.infinite.policy} onChange={(e) => set("infinite", r.feature, e.target.value)}>
                      <option value="missing">treat as missing</option>
                      <option value="clip">clip to the finite range</option>
                    </select>{" "}
                    <span className="muted">{formatCount(r.infinite.cells)} cells</span>
                  </>
                ) : "—"}
              </td>
              <td>
                {r.sentinel ? (
                  <label className="row">
                    <input type="checkbox" data-testid={`sentinel-${r.feature}`} data-tour-id={`sentinel-${r.feature}`} checked={r.sentinel.treated_as_missing}
                      onChange={(e) => set("sentinel_is_missing", r.feature, e.target.checked)} />
                    treat {r.sentinel.value} as missing ({formatCount(r.sentinel.cells)} cells)
                  </label>
                ) : "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Preview({ preview }: { preview: DatasetResponse["preview"] }) {
  if (!preview) return null;
  return (
    <div className="panel" data-testid="preview">
      <h2 id="preview-title">First {preview.rows.length} rows</h2>
      {/* scrollable, so it must be reachable by keyboard (arrow keys scroll it) */}
      <div className="table-scroll" tabIndex={0} role="region" aria-labelledby="preview-title">
        <table>
          <thead><tr>{preview.columns.map((c) => <th key={c}>{c === "row_id" ? "Row" : c}</th>)}</tr></thead>
          <tbody>
            {preview.rows.map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j}>{String(v)}</td>)}</tr>)}
          </tbody>
        </table>
      </div>
    </div>
  );
}
