import { scaleLinear } from "d3-scale";
import { useState } from "react";
import { go } from "../app/actions";
import { EmptyState, ErrorState, InlineProgress } from "../app/states";
import { AxisBottom, AxisLeft } from "../charts/Axis";
import { Frame } from "../charts/Frame";
import { Bars, BoxPlot, Heatmap, Line } from "../charts/marks";
import { formatCount, formatRate, formatSig3 } from "../format/format";
import { markCompleted, store, useStore } from "../state/store";
import { useApi } from "../state/useApi";
import { DataTable } from "../ui/DataTable";

interface Summary {
  rows: number;
  features: number;
  n_pos: number;
  n_neg: number;
  ratio: string;
  prevalence: number;
  missing_total: number;
  data_part: string;
}

interface FeatureRow {
  feature: string;
  min: number | null;
  max: number | null;
  mean: number | null;
  median: number | null;
  std: number | null;
  unique: number;
  missing_pct: number;
  auc: number | null;
  ks: number | null;
  excluded: boolean;
}

interface Box {
  q1: number;
  median: number;
  q3: number;
  whisker_low: number;
  whisker_high: number;
  outliers: number;
}

export interface Distribution {
  feature: string;
  edges: number[];
  pos_counts: number[];
  neg_counts: number[];
  kde_grid: number[];
  pos_kde: number[] | null;
  neg_kde: number[] | null;
  pos_box: Box | null;
  neg_box: Box | null;
  data_part: string;
}

interface Correlation {
  order: string[];
  matrix: (number | null)[][];
  method: string;
}

const num = (v: number | null) => (v === null ? "—" : formatSig3(v));

export function Profile() {
  const mode = useStore((s) => s.mode);
  const session = useStore((s) => s.session);
  const profile = useApi<{ summary: Summary; features: FeatureRow[]; data_part: string }>(
    "profile", session ? () => store.api.get("/api/profile") : null, [session?.session_id]);
  const [selected, setSelected] = useState<string | null>(null);
  if (!session) {
    return <EmptyState title="No dataset yet" text="Load a file or a synthetic dataset to see its profile."
      action={{ label: "Load a file", onClick: () => go("load") }} />;
  }
  if (profile.error) return <ErrorState error={profile.error} onRetry={profile.reload} />;
  if (!profile.data) return <InlineProgress label="Profiling the data" />;
  const { summary, features } = profile.data;
  const current = selected ?? features[0]?.feature ?? null;
  return (
    <section className="stack" data-testid="screen-profile" aria-labelledby="profile-title">
      <div className="row">
        <h1 id="profile-title">Profile</h1>
        <span className="badge" data-testid="data-part">{profile.data.data_part}</span>
      </div>
      <div className="cards" data-testid="summary-bar" data-tour-id="profile-summary">
        <div className="card"><div className="muted">Rows</div><div className="value" data-testid="sum-rows">{formatCount(summary.rows)}</div></div>
        <div className="card"><div className="muted">Features</div><div className="value" data-testid="sum-features">{formatCount(summary.features)}</div></div>
        <div className="card"><div className="muted">True : false</div><div className="value" data-testid="sum-ratio">{summary.ratio}</div></div>
        <div className="card"><div className="muted">Prevalence</div><div className="value" data-testid="sum-prevalence">{formatRate(summary.prevalence, mode)}</div></div>
        <div className="card"><div className="muted">Missing cells</div><div className="value" data-testid="sum-missing">{formatCount(summary.missing_total)}</div></div>
      </div>
      <div className="panel">
        <h2>Features</h2>
        <DataTable<FeatureRow>
          caption="Features with summary statistics and separation"
          testId="profile-table"
          rows={features}
          rowKey={(r) => r.feature}
          defaultSort={{ key: "auc", desc: true }}
          sinkLast={(r) => r.excluded}
          selected={current}
          onSelect={(r) => setSelected(r.feature)}
          onOpen={(r) => setSelected(r.feature)}
          rowClass={(r) => (r.excluded ? "greyed" : "")}
          columns={[
            { key: "feature", label: "Feature", render: (r) => r.feature, sort: (r) => r.feature },
            { key: "auc", label: "AUC", numeric: true, render: (r) => num(r.auc), sort: (r) => r.auc, title: "direction-corrected" },
            { key: "ks", label: "KS", numeric: true, render: (r) => num(r.ks), sort: (r) => r.ks },
            { key: "missing", label: "Missing %", numeric: true, render: (r) => `${r.missing_pct.toFixed(1)}%`, sort: (r) => r.missing_pct },
            { key: "min", label: "Min", numeric: true, render: (r) => num(r.min), sort: (r) => r.min },
            { key: "median", label: "Median", numeric: true, render: (r) => num(r.median), sort: (r) => r.median },
            { key: "max", label: "Max", numeric: true, render: (r) => num(r.max), sort: (r) => r.max },
            ...(mode === "expert"
              ? [
                  { key: "mean", label: "Mean", numeric: true, render: (r: FeatureRow) => num(r.mean), sort: (r: FeatureRow) => r.mean },
                  { key: "std", label: "Std", numeric: true, render: (r: FeatureRow) => num(r.std), sort: (r: FeatureRow) => r.std },
                  { key: "unique", label: "Unique", numeric: true, render: (r: FeatureRow) => formatCount(r.unique), sort: (r: FeatureRow) => r.unique },
                ]
              : []),
          ]}
        />
      </div>
      {current && (
        <div className="row">
          <button type="button" className="primary" data-testid="pick-feature"
            onClick={() => {
              store.set({ feature: current, threshold: null });
              markCompleted("profile"); // the same step forward as Next (Profile has no warnings to hold it)
              go("single");
            }}>
            Pick “{current}” for a threshold
          </button>
        </div>
      )}
      <div className="chart-grid">
        {current && <FeatureDistribution feature={current} />}
        <CorrelationHeatmap />
      </div>
    </section>
  );
}

function FeatureDistribution({ feature }: { feature: string }) {
  const d = useApi<Distribution>("distribution", () => store.api.get(`/api/profile/feature/${encodeURIComponent(feature)}`), [feature]);
  const [kde, setKde] = useState(false);
  if (d.error) return <ErrorState error={d.error} onRetry={d.reload} />;
  if (!d.data) return <div className="panel"><InlineProgress label="Loading the distribution" /></div>;
  const dist = d.data;
  return (
    <div className="panel" data-testid="profile-distribution" data-tour-id="profile-distribution">
      <div className="row">
        <h2>{feature}</h2>
        <label className="switch">
          <input type="checkbox" data-testid="toggle-kde" checked={kde} onChange={(e) => setKde(e.target.checked)} />
          Smoothed (KDE)
        </label>
      </div>
      <Histogram dist={dist} kde={kde} title={`Distribution of ${feature} by class`} />
    </div>
  );
}

export function Histogram({ dist, kde, title, children, share = false }: {
  dist: Distribution; kde: boolean; title: string; share?: boolean;
  children?: (s: { x: ReturnType<typeof scaleLinear<number, number>>; y: ReturnType<typeof scaleLinear<number, number>>; height: number }) => React.ReactNode;
}) {
  const edges = dist.edges;
  const lo = edges[0] ?? 0;
  const hi = edges[edges.length - 1] ?? 1;
  // "share of each class": each class's bins sum to 1, so a rare class stays visible
  const totalPos = dist.pos_counts.reduce((a, b) => a + b, 0) || 1;
  const totalNeg = dist.neg_counts.reduce((a, b) => a + b, 0) || 1;
  const pos = share ? dist.pos_counts.map((c) => c / totalPos) : dist.pos_counts;
  const neg = share ? dist.neg_counts.map((c) => c / totalNeg) : dist.neg_counts;
  const ymax = Math.max(share ? 1e-9 : 1, ...pos, ...neg);
  const rows = dist.pos_counts.map((c, i) => [formatSig3(edges[i] ?? 0), formatSig3(edges[i + 1] ?? 0), c, dist.neg_counts[i] ?? 0]);
  return (
    <Frame title={title} testId="histogram" margins={{ top: 40, bottom: 70 }} interactive={Boolean(children)}
      table={{ columns: ["from", "to", "true events", "false events"], rows }}>
      {({ width, height }) => {
        const x = scaleLinear().domain([lo, hi]).range([0, width]);
        const y = scaleLinear().domain([0, ymax]).nice().range([height, 0]);
        const boxH = 10;
        const kmax = Math.max(1e-12, ...(dist.pos_kde ?? []), ...(dist.neg_kde ?? []));
        const ky = scaleLinear().domain([0, kmax]).range([height, 0]);
        return (
          <>
            <AxisLeft scale={y} label={share ? "Share of class" : "Events"}
              {...(share ? { format: (v: number) => `${Math.round(v * 100)}%` } : {})} />
            <AxisBottom scale={x} height={height} />
            {!kde && <Bars edges={edges} counts={neg} x={x} y={y} cls="false" />}
            {!kde && <Bars edges={edges} counts={pos} x={x} y={y} cls="true" />}
            {kde && dist.neg_kde && <Line xs={dist.kde_grid} ys={dist.neg_kde} x={x} y={ky} className="line-false" testId="kde-false" />}
            {kde && dist.pos_kde && <Line xs={dist.kde_grid} ys={dist.pos_kde} x={x} y={ky} className="line-true" testId="kde-true" />}
            <g transform={`translate(0,${height + 40})`}>
              <BoxPlot stats={dist.pos_box} x={x} y0={0} h={boxH} cls="true" />
              <BoxPlot stats={dist.neg_box} x={x} y0={boxH + 4} h={boxH} cls="false" />
            </g>
            <g className="legend" transform={`translate(${Math.max(0, width - 190)},-36)`}>
              <rect width={10} height={10} className="series-true" />
              <text x={14} y={9}>true events</text>
              <rect x={95} width={10} height={10} className="series-false" />
              <text x={109} y={9}>false events</text>
            </g>
            {children?.({ x, y, height })}
          </>
        );
      }}
    </Frame>
  );
}

function CorrelationHeatmap() {
  const c = useApi<Correlation>("correlation", () => store.api.get("/api/profile/correlation"), []);
  if (c.error) return <ErrorState error={c.error} onRetry={c.reload} />;
  if (!c.data) return <div className="panel"><InlineProgress label="Computing correlations" /></div>;
  const { order, matrix } = c.data;
  const color = (v: number | null) => {
    if (v === null) return "var(--surface-alt)";
    const a = Math.min(1, Math.abs(v));
    return v >= 0 ? `rgba(11,107,176,${a})` : `rgba(192,86,11,${a})`;
  };
  return (
    <div className="panel" data-testid="profile-heatmap">
      <h2>Correlation (Spearman, clustered)</h2>
      <Frame title="Feature correlation, clustered order" square maxSize={420} margins={{ left: 90, bottom: 90, top: 8, right: 8 }}
        table={{ columns: ["", ...order], rows: matrix.map((r, i) => [order[i] ?? "", ...r.map((v) => (v === null ? "—" : v.toFixed(2)))]) }}>
        {({ width }) => (
          <>
            <Heatmap matrix={matrix} labels={order} size={width} color={color} />
            {order.map((f, i) => (
              <text key={f} x={-6} y={(i + 0.5) * (width / order.length)} dy="0.32em" textAnchor="end" data-testid="heatmap-label">{f}</text>
            ))}
          </>
        )}
      </Frame>
    </div>
  );
}
