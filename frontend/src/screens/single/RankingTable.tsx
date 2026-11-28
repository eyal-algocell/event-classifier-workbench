import { InlineProgress } from "../../app/states";
import type { Ranking, RankingRow } from "../../api/types";
import { InfoIcon } from "../../drawer/InfoIcon";
import { useWarnings, WarningBadge } from "../../drawer/warnings";
import { formatCi, formatRate, formatSig3 } from "../../format/format";
import { useStore } from "../../state/store";
import { DataTable } from "../../ui/DataTable";

function Sparkline({ s }: { s: RankingRow["sparkline"] }) {
  if (!s) return null;
  const w = 72;
  const h = 18;
  const max = Math.max(1, ...s.pos, ...s.neg);
  const bw = w / s.pos.length;
  return (
    <svg width={w} height={h} className="chart sparkline" role="img" aria-label="class histogram">
      {s.neg.map((c, i) => <rect key={`n${i}`} className="series-false" opacity={0.5} x={i * bw} width={bw - 0.5} y={h - (c / max) * h} height={(c / max) * h} />)}
      {s.pos.map((c, i) => <rect key={`p${i}`} className="series-true" opacity={0.5} x={i * bw} width={bw - 0.5} y={h - (c / max) * h} height={(c / max) * h} />)}
    </svg>
  );
}

const num = (v: number | null | undefined) => (v === null || v === undefined ? "—" : formatSig3(v));

export function RankingTable({ ranking, onOpen, refreshing = false }: { ranking: Ranking; onOpen: (f: string) => void; refreshing?: boolean }) {
  const mode = useStore((s) => s.mode);
  const feature = useStore((s) => s.feature);
  const fpr = ranking.rows[0]?.target_fpr_used ?? 0.1;
  const wide = ranking.rows.filter((r) => r.warnings?.includes("auc_ci_wide")).map((r) => ({
    key: `auc_ci_wide-${r.feature}`,
    text: "The 95% interval for this AUC is wider than 0.1: the ranking is uncertain.",
    about: `AUC of ${r.feature}`,
  }));
  useWarnings("ranking", wide);
  return (
    <div className="panel" data-testid="ranking" data-tour-id="ranking">
      <div className="row">
        <h2>Features ranked by separation</h2>
        <span className="badge">{ranking.part}</span>
        {refreshing && <InlineProgress label="Updating the ranking" />}
      </div>
      <DataTable<RankingRow>
        caption="Features ranked by direction-corrected AUC"
        testId="ranking-table"
        rows={ranking.rows}
        rowKey={(r) => r.feature}
        defaultSort={{ key: "auc", desc: true }}
        sinkLast={(r) => r.excluded}
        selected={feature}
        onSelect={(r) => !r.excluded && onOpen(r.feature)}
        onOpen={(r) => !r.excluded && onOpen(r.feature)}
        rowClass={(r) => (r.excluded ? "greyed" : "")}
        rowTourId={(r) => `feature-${r.feature}`}
        columns={[
          { key: "feature", label: "Feature", sort: (r) => r.feature,
            render: (r) => (
              <span>
                {r.feature}
                {r.excluded && <span className="muted" data-testid="excluded-reason"> — {r.unavailable ?? "excluded: one value on almost every row"}</span>}
              </span>
            ) },
          { key: "direction", label: "Direction", sort: (r) => r.direction ?? "",
            render: (r) => (r.direction === "lower" ? "lower is true" : r.direction === "upper" ? "higher is true" : "—") },
          { key: "auc", label: <>AUC [95% CI]</>, info: <InfoIcon metric="auc" label="AUC" />, numeric: true, sort: (r) => r.auc_corrected,
            title: "direction-corrected",
            render: (r) => (r.auc_corrected === null ? "—" : (
              <>
                {`${formatSig3(r.auc_corrected)} ${r.auc_ci ? formatCi(r.auc_ci[0], r.auc_ci[1], "expert") : ""}`}
                {r.warnings?.includes("auc_ci_wide") && (
                  <WarningBadge w={{ key: `auc_ci_wide-${r.feature}`, text: "wide interval", about: `AUC of ${r.feature}` }} />
                )}
              </>
            )) },
          { key: "pauc", label: <>pAUC</>, info: <InfoIcon metric="partial_auc" label="pAUC" />, numeric: true, sort: (r) => r.pauc?.standardized ?? null,
            render: (r) => num(r.pauc?.standardized) },
          { key: "ks", label: <>KS</>, info: <InfoIcon metric="ks" label="KS" />, numeric: true, sort: (r) => r.ks, render: (r) => num(r.ks) },
          { key: "tpr", label: <>TPR at FPR {formatRate(fpr, "guided")}</>, info: <InfoIcon metric="tpr" label="TPR" />, numeric: true,
            sort: (r) => r.tpr_at_target_fpr, render: (r) => formatRate(r.tpr_at_target_fpr, mode) },
          { key: "youden", label: <>Youden J (threshold)</>, info: <InfoIcon metric="youden_j" label="Youden J" />, numeric: true,
            sort: (r) => r.youden_j,
            render: (r) => (r.youden_j === null ? "—" : `${formatSig3(r.youden_j)} (${typeof r.youden_threshold === "number" ? formatSig3(r.youden_threshold) : "—"})`) },
          { key: "missing", label: "Missing %", numeric: true, sort: (r) => r.missing_pct, render: (r) => `${r.missing_pct.toFixed(1)}%` },
          { key: "spark", label: "Classes", render: (r) => <Sparkline s={r.sparkline} /> },
        ]}
      />
      {mode === "expert" && ranking.pairwise && <PairwiseMatrix pw={ranking.pairwise as { features: string[]; p: (number | null)[][] }} />}
    </div>
  );
}

function PairwiseMatrix({ pw }: { pw: { features: string[]; p: (number | null)[][] } }) {
  return (
    <div data-testid="pairwise">
      <h3>Paired DeLong p-values (top {pw.features.length})</h3>
      <table>
        <thead><tr><th />{pw.features.map((f) => <th key={f} className="num">{f}</th>)}</tr></thead>
        <tbody>
          {pw.features.map((f, i) => (
            <tr key={f}>
              <th scope="row">{f}</th>
              {pw.p[i]?.map((v, j) => <td key={j} className="num">{i === j ? "—" : v === null ? "n/a" : v < 0.001 ? "<0.001" : v.toFixed(3)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
