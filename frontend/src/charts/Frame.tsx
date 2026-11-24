import { useId, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { ExportMenu } from "./ExportMenu";

export interface Margins {
  top: number;
  right: number;
  bottom: number;
  left: number;
}

export interface TableAlt {
  columns: string[];
  rows: (string | number)[][];
}

export interface FrameProps {
  title: string;
  /** Plot area with equal width and height (ROC, PR). */
  square?: boolean;
  /** Fixed outer width (tests); otherwise the container width is measured. */
  width?: number;
  height?: number;
  maxSize?: number;
  margins?: Partial<Margins>;
  table: TableAlt;
  testId?: string;
  className?: string;
  children: (plot: { width: number; height: number; m: Margins }) => ReactNode;
  overlay?: ReactNode;
  /** The plot holds keyboard controls (sliders, handles): a group, not an image, since an
   * image may not contain focusable elements. */
  interactive?: boolean;
}

const DEFAULT: Margins = { top: 12, right: 16, bottom: 40, left: 48 };

/** Chart frame: titled SVG with a table alternative, optional square plot area, export. */
export function Frame(props: FrameProps) {
  const { title, square = false, table, testId, className = "" } = props;
  const ref = useRef<HTMLDivElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const [measured, setMeasured] = useState(props.width ?? 480);
  const id = useId();
  const m: Margins = { ...DEFAULT, ...props.margins };

  useLayoutEffect(() => {
    if (props.width !== undefined || !ref.current) return;
    const el = ref.current;
    const update = () => setMeasured(Math.max(160, Math.floor(el.clientWidth)));
    update();
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(update) : null;
    ro?.observe(el);
    return () => ro?.disconnect();
  }, [props.width]);

  const outer = Math.min(props.width ?? measured, props.maxSize ?? Infinity);
  let plotW = Math.max(40, outer - m.left - m.right);
  let plotH = props.height !== undefined ? Math.max(40, props.height - m.top - m.bottom) : Math.round(plotW * 0.6);
  if (square) {
    const side = Math.min(plotW, props.height !== undefined ? plotH : plotW);
    plotW = side;
    plotH = side;
  }
  const w = plotW + m.left + m.right;
  const h = plotH + m.top + m.bottom;
  return (
    <figure className={`chart ${className}`} ref={ref} data-testid={testId}>
      <figcaption className="row">
        <span id={`${id}-title`} className="chart-title">{title}</span>
        <ExportMenu svgRef={svgRef} title={title} table={table} />
      </figcaption>
      <svg ref={svgRef} width={w} height={h} viewBox={`0 0 ${w} ${h}`} role={props.interactive ? "group" : "img"}
        aria-labelledby={`${id}-title`} aria-describedby={`${id}-table`} xmlns="http://www.w3.org/2000/svg">
        <title>{title}</title>
        <g transform={`translate(${m.left},${m.top})`} data-testid={testId ? `${testId}-plot` : undefined}
          data-plot-width={plotW} data-plot-height={plotH}>
          {props.children({ width: plotW, height: plotH, m })}
        </g>
      </svg>
      {props.overlay}
      <div className="visually-hidden">
      <table id={`${id}-table`}>
        <caption>{title} (data)</caption>
        <thead>
          <tr>{table.columns.map((c) => <th key={c} scope="col">{c}</th>)}</tr>
        </thead>
        <tbody>
          {table.rows.slice(0, 500).map((r, i) => (
            <tr key={i}>{r.map((v, j) => <td key={j}>{v}</td>)}</tr>
          ))}
        </tbody>
      </table>
      </div>
    </figure>
  );
}
