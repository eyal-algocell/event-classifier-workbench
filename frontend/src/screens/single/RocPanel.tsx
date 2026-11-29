import { scaleLinear } from "d3-scale";
import { area as d3area } from "d3-shape";
import { memo, useMemo, useState, type PointerEvent } from "react";
import { line as d3line } from "d3-shape";
import type { RocResult, ThresholdResult } from "../../api/types";
import { AxisBottom, AxisLeft } from "../../charts/Axis";
import { Frame } from "../../charts/Frame";
import { unpack } from "../../charts/packed";
import { Tooltip, type TipState } from "../../charts/Tooltip";
import { InfoIcon } from "../../drawer/InfoIcon";
import { formatCi, formatRate, formatSig3, formatThreshold } from "../../format/format";
import { useStore } from "../../state/store";
import type { Uncertainty } from "./data";

interface PointsProps {
  xs: number[];
  ys: number[];
  thresholds: number[];
  op: { x: number; y: number } | null;
  optimal: { x: number; y: number } | null;
}

function Crosshair({ px, py, height }: { px: number; py: number; height: number }) {
  return (
    <g data-testid="crosshair">
      <line className="crosshair" x1={px} x2={px} y1={py} y2={height} />
      <line className="crosshair" x1={0} x2={px} y1={py} y2={py} />
    </g>
  );
}

/** The curve itself: up to one point per threshold (100,000 at the largest supported
 * size). It depends only on the data and the plot size, never on the threshold, so a
 * slider move must not rebuild it (spec §15, REQ-15-01). */
const CurvePath = memo(function CurvePath({ xs, ys, width, height, testId }: {
  xs: number[]; ys: number[]; width: number; height: number; testId: string;
}) {
  const d = useMemo(() => {
    const pts = xs.map((v, i) => [v * width, height - (ys[i] ?? 0) * height] as [number, number]);
    return d3line()(pts) ?? "";
  }, [xs, ys, width, height]);
  return <path className="accent-line" d={d} data-testid={testId} />;
});

function SquareCurve({ title, testId, xLabel, yLabel, p, chance, band, columns }: {
  title: string; testId: string; xLabel: string; yLabel: string; p: PointsProps;
  chance: "diagonal" | { y: number }; band?: Uncertainty["roc_band"] | null; columns: [string, string];
}) {
  const [tip, setTip] = useState<TipState | null>(null);
  const table = useMemo(() => ({
    columns: [columns[0], columns[1], "threshold"],
    rows: p.xs.map((v, i) => [String(v), String(p.ys[i] ?? NaN), String(p.thresholds[i] ?? NaN)]),
  }), [columns, p.xs, p.ys, p.thresholds]);
  return (
    <>
      <Frame title={title} square testId={testId} maxSize={460} table={table}>
        {({ width, height }) => {
          const x = scaleLinear().domain([0, 1]).range([0, width]);
          const y = scaleLinear().domain([0, 1]).range([height, 0]);
          const onMove = (e: PointerEvent<SVGRectElement>) => {
            const r = (e.currentTarget as SVGRectElement).getBoundingClientRect();
            const fx = ((e.clientX - r.left) / r.width);
            let best = 0;
            let bd = Infinity;
            p.xs.forEach((v, i) => {
              const d = Math.abs(v - fx) + Math.abs((p.ys[i] ?? 0) - (1 - (e.clientY - r.top) / r.height)) * 0.25;
              if (d < bd) {
                bd = d;
                best = i;
              }
            });
            setTip({
              x: e.clientX,
              y: e.clientY,
              content: (
                <span data-testid="tooltip-values">
                  {columns[0]} {formatSig3(p.xs[best] ?? NaN)} · {columns[1]} {formatSig3(p.ys[best] ?? NaN)} · threshold {formatThreshold(p.thresholds[best] ?? NaN)}
                </span>
              ),
            });
          };
          const bandPath = band
            ? d3area<number>()
                .x((_, i) => x(band.grid[i] ?? 0))
                .y0((_, i) => y(band.lower[i] ?? 0))
                .y1((_, i) => y(band.upper[i] ?? 0))(band.grid)
            : null;
          return (
            <>
              <AxisLeft scale={y} label={yLabel} />
              <AxisBottom scale={x} height={height} label={xLabel} />
              {chance === "diagonal" ? (
                <line className="chance" data-testid="chance-line" x1={x(0)} y1={y(0)} x2={x(1)} y2={y(1)} />
              ) : (
                <line className="chance" data-testid="chance-line" x1={x(0)} y1={y(chance.y)} x2={x(1)} y2={y(chance.y)} />
              )}
              {bandPath && <path className="band" d={bandPath} data-testid="roc-band" />}
              <CurvePath xs={p.xs} ys={p.ys} width={width} height={height} testId={`${testId}-curve`} />
              {p.optimal && (
                <circle className="opt-point" data-testid="optimal-point" cx={x(p.optimal.x)} cy={y(p.optimal.y)} r={7} />
              )}
              {p.op && (
                <>
                  <Crosshair px={x(p.op.x)} py={y(p.op.y)} height={height} />
                  <circle className="op-point" data-testid="op-point" cx={x(p.op.x)} cy={y(p.op.y)} r={8}
                    data-x={p.op.x} data-y={p.op.y} />
                </>
              )}
              <rect x={0} y={0} width={width} height={height} fill="transparent" data-testid={`${testId}-hover`}
                onPointerMove={onMove} onPointerLeave={() => setTip(null)} />
            </>
          );
        }}
      </Frame>
      <Tooltip tip={tip} />
    </>
  );
}

const ROC_COLUMNS: [string, string] = ["FPR", "TPR"];
const PR_COLUMNS: [string, string] = ["recall", "precision"];

export function RocPanel({ roc, threshold, optimal, uncertainty, main }: {
  roc: RocResult; threshold: ThresholdResult | null; optimal: ThresholdResult | null;
  uncertainty: Uncertainty | null; main: boolean;
}) {
  const mode = useStore((s) => s.mode);
  const { fpr, tpr, th } = useMemo(
    () => ({ fpr: unpack(roc.roc.fpr), tpr: unpack(roc.roc.tpr), th: unpack(roc.grid.thresholds) }),
    [roc],
  );
  const opOf = (t: ThresholdResult | null) => {
    if (!t) return null;
    const c = t.confusion.counts;
    return { x: c.fp / Math.max(1, c.fp + c.tn), y: c.tp / Math.max(1, c.tp + c.fn) };
  };
  const showOptimal = optimal && threshold && optimal.index !== threshold.index ? opOf(optimal) : null;
  return (
    <div className={`panel ${main ? "main-curve" : "secondary-curve"}`} data-testid="roc-panel" data-tour-id="roc" data-main={main}>
      <div className="row">
        <h2>ROC curve</h2>
        <span className="badge" data-testid="roc-auc">
          AUC {formatSig3(roc.auc)} {formatCi(roc.auc_ci[0], roc.auc_ci[1], "expert")} <InfoIcon metric="auc" label="AUC" />
        </span>
        {roc.badge && <span className="badge warn" data-testid="direction-badge">{roc.badge}</span>}
        <span className="badge">pAUC (FPR ≤ {formatRate(roc.pauc.alpha, mode)}) {formatSig3(roc.pauc.standardized)} <InfoIcon metric="partial_auc" label="pAUC" /></span>
      </div>
      <SquareCurve title="ROC: TPR against FPR" testId="roc"
        xLabel="False positive rate (FPR)" yLabel="True positive rate (TPR)" columns={ROC_COLUMNS}
        p={{ xs: fpr, ys: tpr, thresholds: th, op: opOf(threshold), optimal: showOptimal }}
        chance="diagonal" band={uncertainty?.roc_band ?? null} />
      <p className="muted chart-legend">
        <span className="legend-op" aria-hidden="true">●</span> current threshold
        {showOptimal && <> · <span className="legend-opt" aria-hidden="true">○</span> criterion optimum</>}
        {uncertainty && <> · shaded: 95% bootstrap band</>}
      </p>
    </div>
  );
}

export function PrPanel({ roc, threshold, main }: { roc: RocResult; threshold: ThresholdResult | null; main: boolean }) {
  const { recall, precision, th } = useMemo(() => ({
    recall: unpack(roc.pr.recall),
    precision: unpack(roc.pr.precision),
    th: [Infinity, ...unpack(roc.grid.thresholds).slice(1)],
  }), [roc]);
  const prevalence = roc.grid.P / (roc.grid.P + roc.grid.N);
  const op = threshold
    ? (() => {
        const c = threshold.confusion.counts;
        const called = c.tp + c.fp;
        return called > 0 ? { x: c.tp / Math.max(1, c.tp + c.fn), y: c.tp / called } : null;
      })()
    : null;
  return (
    <div className={`panel ${main ? "main-curve" : "secondary-curve"}`} data-testid="pr-panel" data-tour-id="pr" data-main={main}>
      <div className="row">
        <h2>Precision–recall curve</h2>
        <span className="badge" data-testid="pr-ap">AP {formatSig3(roc.ap)} <InfoIcon metric="average_precision" label="Average precision" /></span>
      </div>
      <SquareCurve title="Precision against recall" testId="pr" xLabel="Recall (TPR)" yLabel="Precision"
        columns={PR_COLUMNS} p={{ xs: recall, ys: precision, thresholds: th, op, optimal: null }}
        chance={{ y: prevalence }} />
      <p className="muted chart-legend">Dashed line: precision of calling every event true ({formatRate(prevalence, "guided")}).</p>
    </div>
  );
}
