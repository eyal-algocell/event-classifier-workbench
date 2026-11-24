import { scaleLinear } from "d3-scale";
import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent, type UIEvent } from "react";
import { ApiError } from "../../api/client";
import { bump } from "../../app/actions";
import { ErrorState, InlineProgress } from "../../app/states";
import { AxisBottom, AxisLeft } from "../../charts/Axis";
import { Frame } from "../../charts/Frame";
import { Contours, Scatter, type Point } from "../../charts/marks";
import { formatCi, formatCount, formatRate, formatSig3 } from "../../format/format";
import { refreshSession, serialCommit, store, useStore } from "../../state/store";
import { useApi } from "../../state/useApi";
import type { ModelSummary } from "./setup";

// --- two-feature view (spec §8.7) -------------------------------------------------------

interface View {
  x: string;
  y: string;
  x_range: [number, number];
  y_range: [number, number];
  points: [number, number, number, boolean][] | null;
  density: { pos: number[][]; neg: number[][]; levels: number[] } | null;
  boundary?: { kind: "line"; segment: [number, number][] } | { kind: "contour"; segments: [number, number][][] }
    | { kind: "rectangles"; rectangles: [[number, number], [number, number]][] };
  part: string;
}

export function TwoFeatureView({ models }: { models: ModelSummary[] }) {
  const mode = useStore((s) => s.mode);
  const usable = models.filter((m) => m.features.length >= 2);
  const [modelId, setModelId] = useState(usable[0]?.id ?? "");
  const model = usable.find((m) => m.id === modelId) ?? usable[0];
  const [axes, setAxes] = useState<[string, string] | null>(null);
  const fx = axes?.[0] ?? model?.features[0] ?? "";
  const fy = axes?.[1] ?? model?.features[1] ?? "";
  const view = useApi<View>("two-feature", model && fx && fy && fx !== fy
    ? () => store.api.get("/api/two-feature", { model: model.id, x: fx, y: fy }) : null, [model?.id, fx, fy]);
  if (!model) return <p className="muted" data-testid="two-feature-empty">Fit a model with two or more features to see its boundary.</p>;
  const all = model.features;
  return (
    <div className="panel stack" data-testid="two-feature">
      <div className="row">
        <h2>Two-feature view</h2>
        <select aria-label="Model" data-testid="tf-model" value={model.id} onChange={(e) => { setModelId(e.target.value); setAxes(null); }}>
          {usable.map((m) => <option key={m.id} value={m.id}>{m.id} ({m.family})</option>)}
        </select>
        <select aria-label="Horizontal axis" data-testid="tf-x" value={fx} onChange={(e) => setAxes([e.target.value, fy])}>
          {all.map((f) => <option key={f} value={f}>{f}</option>)}
        </select>
        <select aria-label="Vertical axis" data-testid="tf-y" value={fy} onChange={(e) => setAxes([fx, e.target.value])}>
          {all.map((f) => <option key={f} value={f}>{f}</option>)}
        </select>
        {view.data && <span className="badge">{view.data.part}</span>}
      </div>
      {view.error && <ErrorState error={view.error} onRetry={view.reload} />}
      {!view.data && !view.error && <InlineProgress label="Drawing the boundary" />}
      {view.data && <TwoFeatureChart v={view.data} editable={mode === "expert"} />}
      <p className="muted chart-legend">
        Filled marks: the model is right; hollow marks: it is wrong. Other features are held at their median.
      </p>
    </div>
  );
}

function TwoFeatureChart({ v, editable }: { v: View; editable: boolean }) {
  const [p1, setP1] = useState<[number, number] | null>(null);
  const [p2, setP2] = useState<[number, number] | null>(null);
  const [rule, setRule] = useState<[number, number] | null>(null);
  const drag = useRef<"p1" | "p2" | "rx" | "ry" | null>(null);
  const [x0, x1] = v.x_range;
  const [y0, y1] = v.y_range;
  const seg = v.boundary?.kind === "line" && v.boundary.segment.length === 2 ? v.boundary.segment : null;
  const a = p1 ?? (seg ? (seg[0] as [number, number]) : [x0 + (x1 - x0) * 0.2, y0 + (y1 - y0) * 0.8]);
  const b = p2 ?? (seg ? (seg[1] as [number, number]) : [x0 + (x1 - x0) * 0.8, y0 + (y1 - y0) * 0.2]);
  const rects = v.boundary?.kind === "rectangles" ? v.boundary.rectangles : null;
  const r0: [number, number] = rule ?? (rects?.[0] ? [rects[0][0][0], rects[0][1][0]] : [(x0 + x1) / 2, (y0 + y1) / 2]);
  const points: Point[] = (v.points ?? []).map(([px, py, c, ok]) => ({ x: px, y: py, cls: c === 1 ? 1 : 0, correct: ok }));
  const positive = (() => {
    const t = points.filter((p) => p.cls === 1);
    return t.length ? [t.reduce((s, p) => s + p.x, 0) / t.length, t.reduce((s, p) => s + p.y, 0) / t.length] : [x1, y1];
  })();
  const saveLine = async (q1: [number, number], q2: [number, number]) => {
    await serialCommit((revision) => store.api.post("/api/two-feature/manual", {
      kind: "line", x: v.x, y: v.y, p1: q1, p2: q2, positive_side: positive, name: "Manual boundary", revision,
    }));
    await refreshSession();
    bump();
  };
  const saveRule = async (t: [number, number]) => {
    await serialCommit((revision) => store.api.post("/api/two-feature/manual", {
      kind: "rule", x: v.x, y: v.y, op1: ">", t1: t[0], op2: ">", t2: t[1], combine: "AND", name: "Manual boundary", revision,
    }));
    await refreshSession();
    bump();
  };
  const table = { columns: [v.x, v.y, "class", "correct"], rows: (v.points ?? []).slice(0, 500).map(([px, py, c, ok]) => [px, py, c, ok ? "yes" : "no"]) };
  return (
    <Frame title={`${v.y} against ${v.x}, coloured by class`} square maxSize={520} testId="tf-chart" table={table} interactive>
      {({ width, height }) => {
        const x = scaleLinear().domain([x0, x1]).range([0, width]);
        const y = scaleLinear().domain([y0, y1]).range([height, 0]);
        const toData = (e: PointerEvent<SVGRectElement>): [number, number] => {
          const r = (e.currentTarget as SVGRectElement).getBoundingClientRect();
          return [x.invert(e.clientX - r.left), y.invert(e.clientY - r.top)];
        };
        const nudge = (which: "p1" | "p2") => (e: KeyboardEvent<SVGCircleElement>) => {
          const dx = (x1 - x0) / 50;
          const dy = (y1 - y0) / 50;
          const [cx, cy] = which === "p1" ? a : b;
          const moves: Record<string, [number, number]> = { ArrowLeft: [-dx, 0], ArrowRight: [dx, 0], ArrowUp: [0, dy], ArrowDown: [0, -dy] };
          const m = moves[e.key];
          if (!m) return;
          e.preventDefault();
          const next: [number, number] = [cx + m[0], cy + m[1]];
          if (which === "p1") setP1(next);
          else setP2(next);
        };
        // only the keys that moved a handle commit (Tab, Shift and the rest change nothing)
        const commitKey = (e: KeyboardEvent<SVGCircleElement>) => {
          if (e.key.startsWith("Arrow")) void saveLine(a as [number, number], b as [number, number]);
        };
        return (
          <>
            <AxisLeft scale={y} label={v.y} />
            <AxisBottom scale={x} height={height} label={v.x} />
            <defs>
              <clipPath id={`tf-clip-${v.x}-${v.y}`.replace(/[^A-Za-z0-9_-]/g, "_")}>
                <rect x={0} y={0} width={width} height={height} />
              </clipPath>
            </defs>
            <g clipPath={`url(#${`tf-clip-${v.x}-${v.y}`.replace(/[^A-Za-z0-9_-]/g, "_")})`}>
            {v.density ? (
              <>
                <Contours grid={v.density.neg} x0={x0} x1={x1} y0={y0} y1={y1} x={x} y={y} levels={v.density.levels} cls="false" />
                <Contours grid={v.density.pos} x0={x0} x1={x1} y0={y0} y1={y1} x={x} y={y} levels={v.density.levels} cls="true" />
              </>
            ) : (
              <Scatter points={points} x={x} y={y} r={3} />
            )}
            {v.boundary?.kind === "line" && seg && (
              <line className="boundary" data-testid="boundary-line" x1={x(seg[0]?.[0] ?? 0)} y1={y(seg[0]?.[1] ?? 0)} x2={x(seg[1]?.[0] ?? 0)} y2={y(seg[1]?.[1] ?? 0)} />
            )}
            {v.boundary?.kind === "contour" && (
              <g data-testid="boundary-contour">
                {v.boundary.segments.map((s, i) => (
                  <line key={i} className="boundary" x1={x(s[0]?.[0] ?? 0)} y1={y(s[0]?.[1] ?? 0)} x2={x(s[1]?.[0] ?? 0)} y2={y(s[1]?.[1] ?? 0)} />
                ))}
              </g>
            )}
            </g>
            {rects && (
              <g data-testid="boundary-rectangles">
                {rects.map(([[rx0, rx1], [ry0, ry1]], i) => (
                  <rect key={i} className="called-true boundary-rect" x={x(rx0)} y={y(ry1)} width={Math.max(0, x(rx1) - x(rx0))} height={Math.max(0, y(ry0) - y(ry1))} />
                ))}
              </g>
            )}
            {editable && !rects && (
              <g data-testid="manual-line">
                <rect x={0} y={0} width={width} height={height} fill="transparent"
                  onPointerMove={(e) => {
                    if (!drag.current || e.buttons !== 1) return;
                    const d = toData(e);
                    if (drag.current === "p1") setP1(d);
                    else setP2(d);
                  }}
                  onPointerUp={() => {
                    if (drag.current) void saveLine(a as [number, number], b as [number, number]);
                    drag.current = null;
                  }} />
                <line className="manual" x1={x(a[0])} y1={y(a[1])} x2={x(b[0])} y2={y(b[1])} />
                {(["p1", "p2"] as const).map((which) => {
                  const [cx, cy] = which === "p1" ? a : b;
                  return (
                    <circle key={which} className="handle" cx={x(cx)} cy={y(cy)} r={7} tabIndex={0} role="slider"
                      data-testid={`manual-${which}`} aria-label={`Boundary end ${which === "p1" ? 1 : 2}`}
                      aria-valuetext={`${v.x} ${formatSig3(cx)}, ${v.y} ${formatSig3(cy)}`}
                      onPointerDown={(e) => {
                        drag.current = which;
                        (e.currentTarget.parentElement?.firstElementChild as Element | null)?.setPointerCapture(e.pointerId);
                      }}
                      onKeyDown={nudge(which)} onKeyUp={commitKey} />
                  );
                })}
              </g>
            )}
            {editable && rects && (
              <g data-testid="manual-rule">
                <rect x={0} y={0} width={width} height={height} fill="transparent"
                  onPointerMove={(e) => {
                    if (!drag.current || e.buttons !== 1) return;
                    const [dx, dy] = toData(e);
                    setRule(drag.current === "rx" ? [dx, r0[1]] : [r0[0], dy]);
                  }}
                  onPointerUp={() => {
                    if (drag.current) void saveRule(r0);
                    drag.current = null;
                  }} />
                <line className="manual" x1={x(r0[0])} x2={x(r0[0])} y1={0} y2={height} />
                <line className="manual" x1={0} x2={width} y1={y(r0[1])} y2={y(r0[1])} />
                <circle className="handle" cx={x(r0[0])} cy={height - 8} r={7} tabIndex={0} role="slider" data-testid="manual-rx"
                  aria-label={`${v.x} threshold`} aria-valuenow={r0[0]}
                  onPointerDown={(e) => {
                    drag.current = "rx";
                    (e.currentTarget.parentElement?.firstElementChild as Element | null)?.setPointerCapture(e.pointerId);
                  }}
                  onKeyDown={(e) => {
                    const k = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
                    if (!k) return;
                    e.preventDefault();
                    setRule([r0[0] + (k * (x1 - x0)) / 50, r0[1]]);
                  }} onKeyUp={(e) => { if (e.key === "ArrowRight" || e.key === "ArrowLeft") void saveRule(r0); }} />
              </g>
            )}
          </>
        );
      }}
    </Frame>
  );
}

// --- error table (spec §9.3) ---------------------------------------------------------------

interface ErrorRow {
  row_id: number;
  label: number;
  prediction: boolean;
  score: number | null;
  margin: number | null;
  margin_train_std: number | null;
  contributions: { term: string; value: number; imputed: boolean }[] | null;
  [k: string]: unknown;
}

interface ErrorPage {
  columns: string[];
  rows: ErrorRow[];
  total: number;
  offset: number;
  counts: Record<string, number>;
  part: string;
}

const ROW_H = 30;
const PAGE = 200;
const TABS: [string, string][] = [["fp", "False positives"], ["fn", "False negatives"], ["near", "Near misses"], ["all", "All"]];

export function ErrorTable({ targets }: { targets: { id: string; label: string }[] }) {
  const [target, setTarget] = useState(targets[0]?.id ?? "");
  const [tab, setTab] = useState("fp");
  const [first, setFirst] = useState<ErrorPage | null>(null);
  const [pages, setPages] = useState<Map<number, ErrorRow[]>>(new Map());
  const [scrollTop, setScrollTop] = useState(0);
  const [error, setError] = useState<ApiError | null>(null);
  const [focusIdx, setFocusIdx] = useState(0);
  const box = useRef<HTMLDivElement>(null);
  const loading = useRef(new Set<number>());
  const epoch = useStore((s) => s.epoch);

  useEffect(() => {
    if (!target) return;
    let live = true;
    loading.current = new Set();
    store.latest("errors", () => store.api.get<ErrorPage>("/api/errors", { target, part: "validation", tab, offset: 0, limit: PAGE }))
      .then((p) => {
        if (live && p) {
          setFirst(p);
          setPages(new Map([[0, p.rows]]));
          setError(null);
        }
      })
      .catch((e: unknown) => live && e instanceof ApiError && setError(e));
    return () => {
      live = false;
    };
  }, [target, tab, epoch]);

  const total = first?.total ?? 0;
  const viewH = 420;
  const start = Math.max(0, Math.floor(scrollTop / ROW_H) - 5);
  const end = Math.min(total, start + Math.ceil(viewH / ROW_H) + 10);
  useEffect(() => {
    for (let pageStart = Math.floor(start / PAGE) * PAGE; pageStart < end; pageStart += PAGE) {
      if (pages.has(pageStart) || loading.current.has(pageStart)) continue;
      loading.current.add(pageStart);
      void store.api.get<ErrorPage>("/api/errors", { target, part: "validation", tab, offset: pageStart, limit: PAGE })
        .then((p) => setPages((m) => new Map(m).set(pageStart, p.rows)));
    }
  }, [start, end, pages, target, tab]);

  const rowAt = (i: number) => pages.get(Math.floor(i / PAGE) * PAGE)?.[i % PAGE];
  const features = (first?.columns ?? []).filter((c) => !["row_id", "label", "prediction", "score", "margin", "margin_train_std"].includes(c));
  const hasContrib = Boolean(first?.rows[0]?.contributions);
  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const step = e.key === "ArrowDown" ? 1 : e.key === "ArrowUp" ? -1 : e.key === "PageDown" ? 10 : e.key === "PageUp" ? -10 : 0;
    if (!step) return;
    e.preventDefault();
    const next = Math.min(total - 1, Math.max(0, focusIdx + step));
    setFocusIdx(next);
    const el = box.current;
    if (el) {
      const top = next * ROW_H;
      if (top < el.scrollTop) el.scrollTop = top;
      else if (top + ROW_H > el.scrollTop + viewH - ROW_H) el.scrollTop = top - viewH + 2 * ROW_H;
    }
  };
  const grid = `70px 60px 70px 90px 90px 130px ${features.map(() => "110px").join(" ")}${hasContrib ? " 180px" : ""}`;
  return (
    <div className="panel stack" data-testid="error-table">
      <div className="row">
        <h2>Errors</h2>
        <select aria-label="Model or feature" data-testid="errors-target" value={target} onChange={(e) => setTarget(e.target.value)}>
          {targets.map((t) => <option key={t.id} value={t.id}>{t.label}</option>)}
        </select>
        {first && <span className="badge">{first.part}</span>}
        <a href={`/api/errors.csv?${new URLSearchParams({ target, part: "validation", tab }).toString()}`}
          download data-testid="errors-csv">Export CSV</a>
      </div>
      <div className="row" role="tablist" aria-label="Which rows">
        {TABS.map(([id, label]) => (
          <button key={id} type="button" role="tab" aria-selected={tab === id} data-testid={`errors-tab-${id}`}
            className={tab === id ? "primary" : ""} onClick={() => { setTab(id); setScrollTop(0); setFocusIdx(0); if (box.current) box.current.scrollTop = 0; }}>
            {label} ({formatCount(first?.counts[id] ?? null)})
          </button>
        ))}
      </div>
      {error && <ErrorState error={{ code: error.code, message: error.message, action: error.action }} />}
      <div className="vtable" role="grid" aria-rowcount={total} aria-label="Error rows" data-testid="errors-grid">
        <div className="vrow vhead" role="row" style={{ gridTemplateColumns: grid }}>
          {["Row", "Label", "Called", "Score", "Margin", "Margin (Train SD)", ...features, ...(hasContrib ? ["Contributions"] : [])].map((h) => (
            <span key={h} role="columnheader" className="vcell" title={h}>{h}</span>
          ))}
        </div>
        <div className="vbody" role="rowgroup" ref={box} tabIndex={0} data-testid="errors-scroll" style={{ height: viewH }}
          onScroll={(e: UIEvent<HTMLDivElement>) => setScrollTop(e.currentTarget.scrollTop)} onKeyDown={onKey}>
          <div role="presentation" style={{ height: total * ROW_H, position: "relative" }}>
            {Array.from({ length: Math.max(0, end - start) }, (_, k) => {
              const i = start + k;
              const r = rowAt(i);
              return (
                <div key={i} className={`vrow ${i === focusIdx ? "focused" : ""}`} role="row" aria-rowindex={i + 2}
                  data-testid="error-row" data-row-id={r?.row_id ?? ""}
                  style={{ top: i * ROW_H, height: ROW_H, gridTemplateColumns: grid }}>
                  {r ? (
                    <>
                      <span role="gridcell">{r.row_id}</span>
                      <span role="gridcell">{r.label === 1 ? "true" : "false"}</span>
                      <span role="gridcell">{r.prediction ? "true" : "false"}</span>
                      <span role="gridcell" className="num">{r.score === null ? "—" : formatSig3(r.score)}</span>
                      <span role="gridcell" className="num">{r.margin === null ? "—" : formatSig3(r.margin)}</span>
                      <span role="gridcell" className="num">{r.margin_train_std === null ? "—" : formatSig3(r.margin_train_std)}</span>
                      {features.map((f) => <span key={f} role="gridcell" className="num">{typeof r[f] === "number" ? formatSig3(r[f] as number) : String(r[f] ?? "—")}</span>)}
                      {hasContrib && <span role="gridcell"><ContributionBar c={r.contributions} /></span>}
                    </>
                  ) : <span role="gridcell" className="muted">…</span>}
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}

function ContributionBar({ c }: { c: ErrorRow["contributions"] }) {
  if (!c) return null;
  const max = Math.max(1e-12, ...c.map((t) => Math.abs(t.value)));
  const w = 170;
  const bw = w / Math.max(1, c.length);
  return (
    <svg width={w} height={22} className="chart contrib" data-testid="contribution-bar" role="img"
      aria-label={c.map((t) => `${t.term} ${formatSig3(t.value)}${t.imputed ? " (imputed)" : ""}`).join(", ")}>
      <line x1={0} x2={w} y1={11} y2={11} className="contrib-axis" />
      {c.map((t, i) => {
        const h = (Math.abs(t.value) / max) * 10;
        return (
          <rect key={t.term} x={i * bw + 1} width={Math.max(1, bw - 2)} y={t.value >= 0 ? 11 - h : 11} height={Math.max(0.5, h)}
            className={t.value >= 0 ? "series-true" : "series-false"} opacity={t.imputed ? 0.3 : 0.8}>
            <title>{`${t.term}: ${formatSig3(t.value)}${t.imputed ? " (imputed)" : ""}`}</title>
          </rect>
        );
      })}
    </svg>
  );
}

// --- slices (spec §9.4) -----------------------------------------------------------------

interface Slice {
  label: string;
  n: number;
  n_pos: number;
  n_neg: number;
  prevalence: number;
  tpr: number | null;
  tpr_ci: [number | null, number | null];
  fpr: number | null;
  fpr_ci: [number | null, number | null];
  tpr_flag: boolean;
  fpr_flag: boolean;
  greyed: boolean;
}

export function Slices({ targets, features }: { targets: { id: string; label: string }[]; features: string[] }) {
  const mode = useStore((s) => s.mode);
  const [target, setTarget] = useState(targets[0]?.id ?? "");
  const [feature, setFeature] = useState(features[0] ?? "");
  const s = useApi<{ slices: Slice[] }>("slices", target && feature
    ? () => store.api.get("/api/slices", { target, feature, part: "validation" }) : null, [target, feature]);
  return (
    <div className="panel stack" data-testid="slices">
      <div className="row">
        <h2>Where it fails: slices</h2>
        <select aria-label="Model or feature" data-testid="slices-target" value={target} onChange={(e) => setTarget(e.target.value)}>
          {targets.map((t) => <option key={t.id} value={t.id}>{t.label}</option>)}
        </select>
        <select aria-label="Slice by" data-testid="slices-feature" value={feature} onChange={(e) => setFeature(e.target.value)}>
          {features.map((f) => <option key={f} value={f}>by {f}</option>)}
        </select>
      </div>
      {s.error && <ErrorState error={s.error} onRetry={s.reload} />}
      {!s.data && !s.error && <InlineProgress label="Slicing" />}
      {s.data && (
        <table data-testid="slices-table">
          <thead>
            <tr><th>Slice</th><th className="num">Rows</th><th className="num">True share</th><th className="num">TPR [95% CI]</th><th className="num">FPR [95% CI]</th><th>Flag</th></tr>
          </thead>
          <tbody>
            {s.data.slices.map((r) => (
              <tr key={r.label} className={r.greyed ? "greyed" : ""} data-testid="slice-row"
                data-flagged={r.tpr_flag || r.fpr_flag ? "1" : "0"} data-greyed={r.greyed ? "1" : "0"}>
                <td>{r.label}</td>
                <td className="num">{formatCount(r.n)}</td>
                <td className="num">{formatRate(r.prevalence, mode)}</td>
                <td className="num">{formatRate(r.tpr, mode)} {formatCi(r.tpr_ci[0], r.tpr_ci[1], mode)}</td>
                <td className="num">{formatRate(r.fpr, mode)} {formatCi(r.fpr_ci[0], r.fpr_ci[1], mode)}</td>
                <td>
                  {r.greyed ? <span className="muted">too few events to judge</span>
                    : r.tpr_flag ? <span className="badge warn">⚑ misses more true events</span>
                      : r.fpr_flag ? <span className="badge warn">⚑ more false alarms</span> : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
