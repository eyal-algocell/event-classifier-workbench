import { contours } from "d3-contour";
import { geoPath } from "./geo";
import type { ScaleLinear } from "d3-scale";
import { line as d3line } from "d3-shape";

type S = ScaleLinear<number, number>;

export function Line({ xs, ys, x, y, className, testId }: { xs: number[]; ys: number[]; x: S; y: S; className: string; testId?: string }) {
  const pts = xs.map((v, i) => [x(v), y(ys[i] ?? 0)] as [number, number]);
  return <path className={className} d={d3line()(pts) ?? ""} data-testid={testId} />;
}

/** Histogram bars on shared bin edges; `cls` picks the class colour. */
export function Bars({ edges, counts, x, y, cls, opacity = 0.45 }: {
  edges: number[]; counts: number[]; x: S; y: S; cls: "true" | "false"; opacity?: number;
}) {
  return (
    <g className={`series-${cls}`} opacity={opacity} data-testid={`bars-${cls}`}>
      {counts.map((c, i) => {
        const x0 = x(edges[i] ?? 0);
        const x1 = x(edges[i + 1] ?? 0);
        return <rect key={i} x={Math.min(x0, x1)} width={Math.max(0.5, Math.abs(x1 - x0) - 0.5)} y={y(c)} height={Math.max(0, y(0) - y(c))} />;
      })}
    </g>
  );
}

export interface Point {
  x: number;
  y: number;
  cls: 0 | 1;
  correct: boolean;
}

/** Class colour by fill/stroke; correct predictions filled, incorrect hollow (shape cue). */
export function Scatter({ points, x, y, r = 3 }: { points: Point[]; x: S; y: S; r?: number }) {
  return (
    <g data-testid="scatter">
      {points.map((p, i) => (
        <circle key={i} cx={x(p.x)} cy={y(p.y)} r={r}
          className={`series-${p.cls === 1 ? "true" : "false"}${p.correct ? "" : " hollow"}`}
          data-correct={p.correct ? "1" : "0"} />
      ))}
    </g>
  );
}

export function BoxPlot({ stats, x, y0, h, cls }: {
  stats: { q1: number; median: number; q3: number; whisker_low: number; whisker_high: number } | null;
  x: S; y0: number; h: number; cls: "true" | "false";
}) {
  if (!stats) return null;
  const mid = y0 + h / 2;
  return (
    <g className={`series-${cls}`} data-testid={`box-${cls}`}>
      <line x1={x(stats.whisker_low)} x2={x(stats.whisker_high)} y1={mid} y2={mid} strokeWidth={1.5} />
      <rect x={x(stats.q1)} width={Math.max(1, x(stats.q3) - x(stats.q1))} y={y0} height={h} fillOpacity={0.25} />
      <line x1={x(stats.median)} x2={x(stats.median)} y1={y0} y2={y0 + h} strokeWidth={2} />
    </g>
  );
}

export function Heatmap({ matrix, labels, size, color }: {
  matrix: (number | null)[][]; labels: string[]; size: number; color: (v: number | null) => string;
}) {
  const n = labels.length;
  const cell = n ? size / n : 0;
  return (
    <g data-testid="heatmap">
      {matrix.map((row, i) =>
        row.map((v, j) => (
          <rect key={`${i}-${j}`} x={j * cell} y={i * cell} width={cell} height={cell} fill={color(v)}
            data-row={labels[i]} data-col={labels[j]} data-value={v ?? ""}>
            <title>{`${labels[i]} × ${labels[j]}: ${v === null ? "—" : v.toFixed(2)}`}</title>
          </rect>
        )),
      )}
    </g>
  );
}

/** Per-class density contours from a binned grid (used above ~5,000 points). */
export function Contours({ grid, x0, x1, y0, y1, x, y, levels, cls }: {
  grid: number[][]; x0: number; x1: number; y0: number; y1: number; x: S; y: S; levels: number[]; cls: "true" | "false";
}) {
  const nx = grid.length;
  const ny = grid[0]?.length ?? 0;
  if (!nx || !ny) return null;
  const values = new Array<number>(nx * ny);
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) values[j * nx + i] = grid[i]?.[j] ?? 0;
  const gen = contours().size([nx, ny]).thresholds(levels);
  const toPx = (gx: number, gy: number): [number, number] => [x(x0 + (gx / nx) * (x1 - x0)), y(y0 + (gy / ny) * (y1 - y0))];
  return (
    <g className={`line-${cls}`} data-testid={`contours-${cls}`}>
      {gen(values).map((c, k) => <path key={k} d={geoPath(c, toPx)} />)}
    </g>
  );
}
