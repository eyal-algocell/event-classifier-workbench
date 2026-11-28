import { useState } from "react";
import type { ThresholdResult } from "../../api/types";
import { formatRate } from "../../format/format";
import type { SessionSummary } from "../../api/types";
import { bump } from "../../app/actions";
import { serialCommit, setThreshold, store, useStore } from "../../state/store";

interface ParamSpec {
  key: string;
  label: string;
  kind: "rate" | "positive" | "optional-rate";
  default: number | null;
}

interface CriterionSpec {
  id: string;
  label: string;
  params: ParamSpec[];
}

const RATE = (key: string, label: string, d: number): ParamSpec => ({ key, label, kind: "rate", default: d });
const PREV: ParamSpec = { key: "prevalence", label: "Deployment prevalence (optional)", kind: "optional-rate", default: null };

export const CRITERIA: CriterionSpec[] = [
  { id: "youden", label: "Balanced (Youden J)", params: [] },
  { id: "target_fpr", label: "Target false-alarm rate", params: [RATE("alpha", "Maximum FPR", 0.05)] },
  { id: "target_tpr", label: "Target catch rate", params: [RATE("beta", "Minimum TPR", 0.9)] },
  { id: "closest_01", label: "Closest to perfect (0, 1)", params: [] },
  { id: "max_balanced_accuracy", label: "Maximum balanced accuracy", params: [] },
  { id: "target_precision", label: "Target precision", params: [RATE("p", "Minimum precision", 0.9), PREV] },
  { id: "max_fbeta", label: "Maximum Fβ", params: [{ key: "beta", label: "β", kind: "positive", default: 1 }] },
  { id: "max_mcc", label: "Maximum MCC", params: [] },
  { id: "min_cost", label: "Minimum cost", params: [
    { key: "c_fp", label: "Cost of a false alarm", kind: "positive", default: 1 },
    { key: "c_fn", label: "Cost of a missed event", kind: "positive", default: 5 },
    PREV,
  ] },
  { id: "eer", label: "Equal error rate", params: [] },
  { id: "manual", label: "Manual (drag the threshold)", params: [] },
];
const GUIDED = ["youden", "target_fpr", "target_tpr"];

function validate(p: ParamSpec, raw: string): string | null {
  if (p.kind === "optional-rate" && raw.trim() === "") return null;
  const v = Number(raw);
  if (raw.trim() === "" || !Number.isFinite(v)) return "Enter a number.";
  if (p.kind !== "positive" && !(v > 0 && v < 1)) return "Enter a rate between 0 and 1 (e.g. 0.05).";
  if (p.kind === "positive" && !(v > 0)) return "Enter a number above 0.";
  return null;
}

export function CriterionPicker({ feature, current, onApplied, band = false }: {
  feature: string; current: ThresholdResult | null; onApplied: (criterion: string, params: Record<string, number>) => void;
  /** The band form is showing: a criterion applies to a threshold, and applying one here
   * would silently replace the band, so the picker says how to get back instead. */
  band?: boolean;
}) {
  const mode = useStore((s) => s.mode);
  const request = useStore((s) => s.thresholdRequest);
  const options = CRITERIA.filter((c) => mode === "expert" || GUIDED.includes(c.id));
  // The select shows the criterion in effect for this feature. After a manual move it shows
  // the criterion last applied to this feature (what "Reset to criterion" goes back to).
  const remembered = request && request.feature === feature && request.criterion !== "manual" ? request.criterion : null;
  const effective = current && current.criterion !== "manual" ? current.criterion : remembered ?? "youden";
  const [draft, setDraft] = useState<{ base: string; value: string } | null>(null);
  // an unapplied choice lasts until the criterion in effect changes (apply, undo, feature)
  const criterion = draft && draft.base === effective ? draft.value : effective;
  const setCriterion = (value: string) => setDraft({ base: effective, value });
  const hidden = !options.some((o) => o.id === criterion);
  const spec = CRITERIA.find((c) => c.id === criterion) ?? CRITERIA[0];
  const [raw, setRaw] = useState<Record<string, string>>({});
  const value = (p: ParamSpec) => raw[`${criterion}.${p.key}`] ?? (p.default === null ? "" : String(p.default));
  const errors = (spec?.params ?? []).map((p) => [p.key, validate(p, value(p))] as const);
  const valid = errors.every(([, e]) => e === null);

  const apply = () => {
    if (!valid || !spec) return;
    const params: Record<string, number> = {};
    for (const p of spec.params) {
      const v = value(p);
      if (v.trim() !== "") params[p.key] = Number(v);
    }
    if (spec.id === "manual") {
      if (current) void setThreshold({ feature, criterion: "manual", index: current.index }, { commit: true }).catch(() => undefined);
      return;
    }
    onApplied(spec.id, params);
    void setThreshold({ feature, criterion: spec.id, params }, { commit: true }).catch(() => undefined);
  };
  const isManual = current?.criterion === "manual";
  const nearest = current?.nearest_achievable;
  return (
    <div className="panel criterion" data-testid="criterion-picker" data-tour-id="criterion">
      {band ? (
        <p className="note" data-testid="criterion-band-note">
          The band is this feature&apos;s operating point. Choose Threshold in the distribution panel to set a threshold by a criterion.
        </p>
      ) : (
      <div className="row">
        <label htmlFor="criterion">How to choose the threshold</label>
        <select id="criterion" data-testid="criterion-select" data-tour-id="criterion-select" value={criterion}
          onChange={(e) => setCriterion(e.target.value)}>
          {options.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
          {hidden && (
            // an expert criterion stays in effect in guided mode: name it rather than hide it
            <option value={criterion} disabled>{CRITERIA.find((c) => c.id === criterion)?.label ?? criterion} (set in expert mode)</option>
          )}
        </select>
        {spec?.params.map((p) => {
          const err = errors.find(([k]) => k === p.key)?.[1] ?? null;
          const id = `param-${p.key}`;
          return (
            <span key={p.key} className="param">
              <label htmlFor={id}>{p.label}</label>{" "}
              <input id={id} type="text" inputMode="decimal" size={7} data-testid={id} data-tour-id="criterion-param" value={value(p)}
                aria-invalid={err ? "true" : "false"} aria-describedby={err ? `${id}-err` : undefined}
                onChange={(e) => setRaw({ ...raw, [`${criterion}.${p.key}`]: e.target.value })} />
              {err && <span id={`${id}-err`} className="field-error" role="alert" data-testid={`${id}-error`}>{err}</span>}
            </span>
          );
        })}
        <button type="button" className="primary" data-testid="criterion-apply" data-tour-id="criterion-apply" disabled={!valid} onClick={apply}>
          Apply
        </button>
        {isManual && (
          <button type="button" data-testid="reset-criterion" onClick={apply}>Reset to criterion</button>
        )}
      </div>
      )}
      <DeploymentPrevalence />
      {!band && current && !current.feasible && current.message && (
        <div className="note warn" role="status" data-testid="unmet-message">
          <span>{current.message}</span>{" "}
          {nearest && (
            <button type="button" data-testid="use-nearest"
              onClick={() => void setThreshold({ feature, criterion: "manual", index: nearest.index }, { commit: true }).catch(() => undefined)}>
              Use nearest achievable ({formatRate(nearest.fpr, "guided")} FPR)
            </button>
          )}
        </div>
      )}
    </div>
  );
}


/** Expected share of true events in deployment (spec §5.2): precision and NPV are then
 * shown both in the data and at that prevalence. */
function DeploymentPrevalence() {
  const [raw, setRaw] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const save = async () => {
    const v = raw.trim() === "" ? null : Number(raw) / 100;
    if (v !== null && !(v > 0 && v < 1)) {
      setErr("Enter a percentage between 0 and 100.");
      return;
    }
    setErr(null);
    const session = await serialCommit((revision) =>
      store.api.put<SessionSummary>("/api/settings", { revision, deployment_prevalence: v }));
    store.set({ session });
    bump();
  };
  return (
    <div className="row">
      <label htmlFor="deploy-prev">True events in deployment (%, optional)</label>
      <input id="deploy-prev" type="text" inputMode="decimal" size={6} data-testid="deployment-prevalence" data-tour-id="deployment-prevalence"
        value={raw} aria-invalid={err ? "true" : "false"} onChange={(e) => setRaw(e.target.value)} />
      <button type="button" data-testid="deployment-apply" data-tour-id="deployment-apply" onClick={() => void save()}>Set</button>
      {err && <span className="field-error" role="alert">{err}</span>}
    </div>
  );
}
