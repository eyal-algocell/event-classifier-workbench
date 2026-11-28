import type { MetricCard, ThresholdResult } from "../../api/types";
import { InfoIcon } from "../../drawer/InfoIcon";
import { useWarnings, WarningBadge } from "../../drawer/warnings";
import { formatCi, formatCount, formatRate } from "../../format/format";
import { useStore } from "../../state/store";

export const CARD_LABELS: Record<string, string> = {
  tpr: "TPR",
  fpr: "FPR",
  tnr: "TNR",
  precision: "Precision",
  npv: "NPV",
  f1: "F1",
  mcc: "MCC",
  accuracy: "Accuracy",
};
const SHOWN = ["tpr", "fpr", "tnr", "precision", "npv", "f1", "mcc", "accuracy"];

export function ConfusionMatrix({ t }: { t: ThresholdResult }) {
  const mode = useStore((s) => s.mode);
  const c = t.confusion.counts;
  const r = t.confusion.row_pct;
  const cell = (k: "tp" | "fn" | "fp" | "tn", correct: boolean, label: string) => (
    <td className={`cm-cell ${correct ? "cm-correct" : "cm-error"}`} data-testid={`cm-${k}`}>
      <div className="cm-count">{formatCount(c[k])}</div>
      <div className="muted">{formatRate(r[k], "guided")} of row</div>
      <div className="cm-cue">{correct ? "✓ correct" : "✗ error"} · {label}</div>
    </td>
  );
  return (
    <div className="panel" data-testid="confusion-matrix" data-tour-id="confusion">
      <h2>Confusion matrix <span className="badge">{t.part}</span></h2>
      <table className="cm">
        <thead>
          <tr><th /><th scope="col">Called true</th><th scope="col">Called false</th></tr>
        </thead>
        <tbody>
          <tr><th scope="row">True events</th>{cell("tp", true, "TP")}{cell("fn", false, "FN")}</tr>
          <tr><th scope="row">False events</th>{cell("fp", false, "FP")}{cell("tn", true, "TN")}</tr>
        </tbody>
      </table>
      <p data-testid="op-sentence">{t.sentence}</p>
      {mode === "expert" && <p className="muted">Rule: {t.rule}</p>}
    </div>
  );
}

function value(card: MetricCard | undefined, mode: "guided" | "expert", key: string) {
  if (!card) return "—";
  return key === "mcc" ? formatRate(card.value, "expert") : formatRate(card.value, mode);
}

function ci(card: MetricCard | undefined, mode: "guided" | "expert", key: string, boot?: [number | null, number | null]) {
  const c = card?.ci ?? boot;
  if (!c) return "";
  return formatCi(c[0], c[1], key === "mcc" ? "expert" : mode);
}

/** Wilson intervals for proportions; F1 and MCC take the bootstrap interval (spec §9.1). */
export function MetricCards({ t, boot }: { t: ThresholdResult; boot?: Record<string, { ci: [number | null, number | null] }> | null }) {
  const mode = useStore((s) => s.mode);
  const parts = Object.keys(t.parts ?? {});
  const twoParts = parts.length > 1;
  const byKey = (cards: MetricCard[] | undefined) => new Map((cards ?? t.metrics).map((m) => [m.key, m]));
  const main = byKey(t.parts?.[parts[0] ?? ""]);
  const second = twoParts ? byKey(t.parts?.[parts[1] ?? ""]) : null;
  const warns = (t.warnings ?? []).map((w) => ({ key: w.key, text: w.text, about: `${t.feature}, ${w.attaches_to}` }));
  useWarnings("threshold", warns);
  const dep = (t as ThresholdResult & { deployment?: { prevalence: number; precision: number | null; npv: number | null } | null }).deployment;
  return (
    <div className="panel" data-testid="metric-cards" data-tour-id="metric-cards">
      <h2>Metrics{twoParts ? ` — ${parts[0]} and ${parts[1]}` : ""}</h2>
      {warns.length > 0 && <div className="row">{warns.map((w) => <WarningBadge key={w.key} w={w} />)}</div>}
      <div className="cards">
        {SHOWN.map((k) => {
          const label = CARD_LABELS[k] ?? k;
          return (
            <div className="card" key={k} data-testid={`card-${k}`}>
              <div className="row">
                <span className="muted">{label}</span>
                <InfoIcon metric={k} label={label} />
              </div>
              <div className="value" data-testid={`card-${k}-value`}>{value(main.get(k), mode, k)}</div>
              {/* Wilson intervals come with the threshold; bootstrap ones (F1, MCC) arrive later */}
              <div className="muted" data-testid={`card-${k}-ci`} data-source={main.get(k)?.ci ? "wilson" : "bootstrap"}>
                {ci(main.get(k), mode, k, boot?.[k]?.ci)}
              </div>
              {second && (
                <div className="card-second" data-testid={`card-${k}-validation`}>
                  <span className="muted">{parts[1]}: </span>{value(second.get(k), mode, k)}
                </div>
              )}
              {dep && (k === "precision" || k === "npv") && (
                <div className="card-second" data-testid={`card-${k}-deployment`}>
                  <span className="muted">at {formatRate(dep.prevalence, "guided")} prevalence: </span>
                  {formatRate(k === "precision" ? dep.precision : dep.npv, mode)}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
