import type { ScaleLinear } from "d3-scale";

export function AxisBottom({ scale, height, label, ticks = 5, format }: {
  scale: ScaleLinear<number, number>; height: number; label?: string; ticks?: number; format?: (v: number) => string;
}) {
  const [r0, r1] = scale.range();
  const fmt = format ?? scale.tickFormat(ticks);
  return (
    <g className="axis" transform={`translate(0,${height})`}>
      <line x1={r0} x2={r1} y1={0} y2={0} />
      {scale.ticks(ticks).map((t) => (
        <g key={t} transform={`translate(${scale(t)},0)`}>
          <line y2={5} />
          <text y={17} textAnchor="middle">{fmt(t)}</text>
        </g>
      ))}
      {label && <text x={((r0 ?? 0) + (r1 ?? 0)) / 2} y={34} textAnchor="middle">{label}</text>}
    </g>
  );
}

export function AxisLeft({ scale, width = 0, label, ticks = 5, format, grid = false }: {
  scale: ScaleLinear<number, number>; width?: number; label?: string; ticks?: number; format?: (v: number) => string; grid?: boolean;
}) {
  const [r0, r1] = scale.range();
  const fmt = format ?? scale.tickFormat(ticks);
  return (
    <g className="axis">
      <line x1={0} x2={0} y1={r0} y2={r1} />
      {scale.ticks(ticks).map((t) => (
        <g key={t} transform={`translate(0,${scale(t)})`}>
          <line x2={-5} />
          {grid && <line className="gridline" x2={width} stroke="var(--grid-line)" />}
          <text x={-8} dy="0.32em" textAnchor="end">{fmt(t)}</text>
        </g>
      ))}
      {label && (
        <text transform={`translate(-38,${((r0 ?? 0) + (r1 ?? 0)) / 2}) rotate(-90)`} textAnchor="middle">{label}</text>
      )}
    </g>
  );
}
