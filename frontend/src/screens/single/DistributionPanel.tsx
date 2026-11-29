import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import type { RocResult, ThresholdResult } from "../../api/types";
import { ErrorState, InlineProgress } from "../../app/states";
import { unpack } from "../../charts/packed";
import { formatCount, formatThreshold } from "../../format/format";
import { serialCommit, setThreshold, store, useStore } from "../../state/store";
import { Histogram, type Distribution } from "../Profile";
import { loadThreshold, useDistribution } from "./data";
import { endIndex, orderBand, pixelToValue, snapIndex, stepIndex } from "./geometry";

export const BAND_NOTE =
  "A band has two parameters and overfits more easily than a single threshold. Confirm it on validation data.";

interface BandResult extends ThresholdResult {
  a: number;
  b: number;
  mode: "inside" | "outside";
}

/** Throttle to one request per animation frame; the last index always goes out. */
function useFrameThrottle(send: (index: number) => void) {
  const pending = useRef<number | null>(null);
  const scheduled = useRef(false);
  return (index: number) => {
    pending.current = index;
    if (scheduled.current) return;
    scheduled.current = true;
    requestAnimationFrame(() => {
      scheduled.current = false;
      if (pending.current !== null) send(pending.current);
    });
  };
}

export function DistributionPanel({ roc }: { roc: RocResult }) {
  const feature = useStore((s) => s.feature);
  const threshold = useStore((s) => s.threshold);
  const form = useStore((s) => s.form);
  const dist = useDistribution(feature);
  const [bandState, setBand] = useState<BandResult | null>(null);
  // another feature's band is never drawn while this feature's band is on its way
  const band = bandState && bandState.feature === feature ? bandState : null;
  const [bandMode, setBandMode] = useState<"inside" | "outside">("inside");
  const rare = Math.min(roc.grid.P, roc.grid.N) / Math.max(1, roc.grid.P + roc.grid.N) < 0.1;
  const [share, setShare] = useState<boolean | null>(null);
  const thresholds = useMemo(() => unpack(roc.grid.thresholds), [roc]);
  const lastSent = useRef<number | null>(null);
  const keyDown = useRef(false);

  // After undo, redo, opening a session or any other session change, show the operating
  // point the session now holds: a committed band is the feature's operating point, so it
  // opens the band form; with none saved, the threshold form (spec §10.4: no stale value).
  const epoch = useStore((s) => s.epoch);
  useEffect(() => {
    if (!feature) return;
    let live = true;
    void (async () => {
      const s = await store.api.get<{ config?: { features?: Record<string, { band?: { mode: "inside" | "outside"; a: number; b: number } }> } }>("/api/session");
      const saved = s.config?.features?.[feature]?.band;
      if (!live) return;
      if (!saved) {
        if (store.get().form === "band") {
          setBand(null);
          store.set({ form: "threshold" });
        }
        return;
      }
      store.set({ form: "band" });
      setBandMode(saved.mode);
      const r = await store.latest("band", () => store.api.post<BandResult>("/api/band", { feature, mode: saved.mode, a: saved.a, b: saved.b }));
      if (live && r) {
        setBand(r);
        store.set({ threshold: { ...r, index: -1, criterion: "band" } as ThresholdResult });
      }
    })().catch(() => undefined);
    return () => {
      live = false;
    };
  }, [epoch, feature]);

  const send = (index: number, commit = false) => {
    if (!feature) return;
    if (!commit && index === lastSent.current) return;
    lastSent.current = index;
    void setThreshold({ feature, criterion: "manual", index, direction_mode: roc.direction }, { commit }).catch(() => undefined);
  };
  const throttled = useFrameThrottle((i) => send(i));

  if (dist.error) return <ErrorState error={dist.error} onRetry={dist.reload} />;
  if (!dist.data || !feature) return <div className="panel"><InlineProgress label="Loading the distribution" /></div>;
  const d: Distribution & { part: string } = dist.data;
  const lo = d.edges[0] ?? 0;
  const hi = d.edges[d.edges.length - 1] ?? 1;

  const index = threshold && threshold.feature === feature ? threshold.index : null;
  const tval = index !== null ? thresholds[index] ?? NaN : NaN;

  const onKey = (e: KeyboardEvent<SVGGElement>) => {
    if (index === null) return;
    const big = e.shiftKey ? 10 : 1;
    let next: number | null = null;
    if (e.key === "ArrowRight" || e.key === "ArrowUp") next = stepIndex(thresholds, index, big);
    else if (e.key === "ArrowLeft" || e.key === "ArrowDown") next = stepIndex(thresholds, index, -big);
    else if (e.key === "Home") next = endIndex(thresholds, false);
    else if (e.key === "End") next = endIndex(thresholds, true);
    if (next === null) return;
    e.preventDefault();
    keyDown.current = true;
    send(next);
  };
  const onKeyUp = () => {
    if (keyDown.current && lastSent.current !== null) send(lastSent.current, true);
    keyDown.current = false;
  };

  const sendBand = async (a: number, b: number, commit = false, mode = bandMode) => {
    const [x, y] = orderBand(a, b);
    const body = { feature, mode, a: x, b: y };
    let r: BandResult | undefined;
    if (commit) {
      const ticket = store.ticket("band");
      const done = await serialCommit((revision) =>
        store.api.post<BandResult>("/api/band", { ...body, commit: true, revision }));
      store.set((st) => ({ session: st.session ? { ...st.session, revision: done.revision, can_undo: true } : st.session }));
      r = store.isLatest("band", ticket) ? done : undefined;
    } else {
      r = await store.latest("band", () => store.api.post<BandResult>("/api/band", body));
    }
    if (r) {
      setBand(r);
      store.set({ threshold: { ...r, index: -1, criterion: "band" } as ThresholdResult });
    }
  };

  // Back to the threshold form: a committed band stops being the operating point (an
  // undoable commit), and the committed threshold returns.
  const toThreshold = async () => {
    if (!feature) return;
    // clear first: switching the form starts a load of the operating point, which must
    // not still find the band (it would switch the form straight back)
    // the check runs inside the commit queue, after any band commit still queued
    const done = await serialCommit(async (revision) => {
      const s = await store.api.get<{ config?: { features?: Record<string, { band?: unknown }> } }>("/api/session");
      if (!s.config?.features?.[feature]?.band) return null;
      return store.api.post<ThresholdResult>("/api/band/clear", { feature, revision });
    });
    if (done) {
      store.set((st) => ({ session: st.session ? { ...st.session, revision: done.revision, can_undo: true } : st.session }));
    }
    setBand(null);
    store.set({ form: "threshold" });
    await loadThreshold(feature);
  };

  const counts = form === "band" ? band?.confusion.counts : threshold?.confusion.counts;
  return (
    <div className="panel" data-testid="distribution-panel" data-tour-id="distribution">
      <div className="row">
        <h2>Distribution of {feature}</h2>
        <span className="badge" data-testid="dist-part">{d.part}</span>
        <div className="row" role="radiogroup" aria-label="Rule form">
          <label className="switch">
            <input type="radio" name="form" data-testid="form-threshold" checked={form === "threshold"}
              onChange={() => void toThreshold().catch(() => undefined)} /> Threshold
          </label>
          <label className="switch">
            <input type="radio" name="form" data-testid="form-band" data-tour-id="form-band" checked={form === "band"}
              onChange={() => {
                store.set({ form: "band" });
                const q = (lo + hi) / 2;
                void sendBand(q - (hi - lo) / 6, q + (hi - lo) / 6);
              }} /> Band
          </label>
          {form === "band" && (
            <select aria-label="Band mode" data-testid="band-mode" value={bandMode}
              onChange={(e) => {
                const next = e.target.value as "inside" | "outside";
                setBandMode(next);
                // the shading, counts and committed rule all follow the new mode at once
                if (band) void sendBand(band.a, band.b, true, next);
              }}>
              <option value="inside">true inside the band</option>
              <option value="outside">true outside the band</option>
            </select>
          )}
        </div>
      </div>
      {form === "band" && <p className="note warn" data-testid="band-note">{BAND_NOTE}</p>}
      <label className="switch">
        <input type="checkbox" data-testid="toggle-share" checked={share ?? rare} onChange={(e) => setShare(e.target.checked)} />
        Show each class as a share of its own events{rare ? " (true events are rare)" : ""}
      </label>
      <Histogram dist={d} kde={false} share={share ?? rare} title={`Distribution of ${feature} by class, with the rule`}>
        {({ x, height }) => {
          const width = (x.range()[1] ?? 0) - (x.range()[0] ?? 0);
          const clampX = (v: number) => (Number.isFinite(v) ? Math.min(width, Math.max(0, x(v))) : v > 0 ? width : 0);
          const valueAt = (e: PointerEvent<SVGRectElement>) => {
            const rect = (e.currentTarget as SVGRectElement).getBoundingClientRect();
            return pixelToValue(e.clientX - rect.left, rect.width, lo, hi);
          };
          if (form === "band") {
            return <BandLines band={band} x={x} height={height} clampX={clampX} valueAt={valueAt}
              onMove={(a, b) => void sendBand(a, b)} onCommit={(a, b) => void sendBand(a, b, true)} lo={lo} hi={hi} />;
          }
          const lx = clampX(tval);
          const upper = roc.direction === "upper";
          return (
            <g>
              {index !== null && (
                <rect className="called-true" data-testid="called-true-region"
                  x={upper ? lx : 0} width={upper ? width - lx : lx} y={0} height={height} />
              )}
              <rect data-testid="drag-surface" x={0} y={0} width={width} height={height} fill="transparent"
                data-lo={lo} data-hi={hi} style={{ cursor: "ew-resize", touchAction: "none" }}
                onPointerDown={(e) => {
                  try {
                    e.currentTarget.setPointerCapture(e.pointerId);
                  } catch {
                    /* a pointer the browser no longer tracks: the drag still works */
                  }
                  throttled(snapIndex(thresholds, valueAt(e), lo, hi));
                }}
                onPointerMove={(e) => {
                  if (e.buttons !== 1) return;
                  throttled(snapIndex(thresholds, valueAt(e), lo, hi));
                }}
                onPointerUp={(e) => send(snapIndex(thresholds, valueAt(e), lo, hi), true)} />
              {index !== null && threshold && (
                <g role="slider" tabIndex={0} data-testid="threshold-line" data-tour-id="threshold-line"
                  aria-label={`Threshold for ${feature}`} aria-orientation="horizontal"
                  aria-valuemin={lo} aria-valuemax={hi} aria-valuenow={Number.isFinite(tval) ? tval : tval > 0 ? hi : lo}
                  aria-valuetext={threshold.rule} onKeyDown={onKey} onKeyUp={onKeyUp}>
                  <line className="threshold-line" x1={lx} x2={lx} y1={-6} y2={height} />
                  <rect className="threshold-handle" x={lx - 6} y={-12} width={12} height={12} rx={2} />
                </g>
              )}
            </g>
          );
        }}
      </Histogram>
      {counts && (
        <p className="legend-regions" data-testid="region-legend">
          <span className="swatch called" aria-hidden="true" /> Called true: <strong>TP {formatCount(counts.tp)}</strong>, FP {formatCount(counts.fp)}
          {" · "}Called false: FN {formatCount(counts.fn)}, <strong>TN {formatCount(counts.tn)}</strong>
          {form === "threshold" && Number.isFinite(tval) && <span className="muted"> · threshold {formatThreshold(tval)}</span>}
        </p>
      )}
    </div>
  );
}

function BandLines({ band, x, height, clampX, valueAt, onMove, onCommit, lo, hi }: {
  band: BandResult | null; x: (v: number) => number; height: number; clampX: (v: number) => number;
  valueAt: (e: PointerEvent<SVGRectElement>) => number; onMove: (a: number, b: number) => void;
  onCommit: (a: number, b: number) => void; lo: number; hi: number;
}) {
  const drag = useRef<"a" | "b" | null>(null);
  const keyEdges = useRef<[number, number] | null>(null);
  if (!band) return null;
  const ax = clampX(band.a);
  const bx = clampX(band.b);
  const inside = band.mode === "inside";
  const width = Math.max(ax, bx, x(hi));
  const step = (hi - lo) / 40;
  // keys move the edge locally (no commit); releasing the key commits once
  const key = (edge: "a" | "b") => (e: KeyboardEvent<SVGGElement>) => {
    const k = (e.shiftKey ? 10 : 1) * (e.key === "ArrowRight" ? step : e.key === "ArrowLeft" ? -step : 0);
    if (!k) return;
    e.preventDefault();
    const [a0, b0] = keyEdges.current ?? [band.a, band.b];
    const next: [number, number] = edge === "a" ? [a0 + k, b0] : [a0, b0 + k];
    keyEdges.current = orderBand(next[0], next[1]);
    onMove(next[0], next[1]);
  };
  const keyUp = () => {
    if (!keyEdges.current) return;
    const [a1, b1] = keyEdges.current;
    keyEdges.current = null;
    onCommit(a1, b1);
  };
  return (
    <g data-testid="band-lines">
      {inside ? (
        <rect className="called-true" x={ax} width={Math.max(0, bx - ax)} y={0} height={height} />
      ) : (
        <>
          <rect className="called-true" x={0} width={ax} y={0} height={height} />
          <rect className="called-true" x={bx} width={Math.max(0, width - bx)} y={0} height={height} />
        </>
      )}
      <rect data-testid="band-surface" data-lo={lo} data-hi={hi} x={0} y={0} width={width} height={height} fill="transparent"
        style={{ cursor: "ew-resize", touchAction: "none" }}
        onPointerDown={(e) => {
          const v = valueAt(e);
          drag.current = Math.abs(v - band.a) <= Math.abs(v - band.b) ? "a" : "b";
          try {
            e.currentTarget.setPointerCapture(e.pointerId);
          } catch {
            /* a pointer the browser no longer tracks: the drag still works */
          }
        }}
        onPointerMove={(e) => {
          if (e.buttons !== 1 || !drag.current) return;
          const v = valueAt(e);
          onMove(drag.current === "a" ? v : band.a, drag.current === "b" ? v : band.b);
        }}
        onPointerUp={(e) => {
          if (!drag.current) return;
          const v = valueAt(e);
          onCommit(drag.current === "a" ? v : band.a, drag.current === "b" ? v : band.b);
          drag.current = null;
        }} />
      {(["a", "b"] as const).map((edge) => {
        const px = edge === "a" ? ax : bx;
        return (
          <g key={edge} role="slider" tabIndex={0} data-testid={`band-${edge}`} aria-label={`Band edge ${edge}`}
            aria-valuemin={lo} aria-valuemax={hi} aria-valuenow={edge === "a" ? band.a : band.b}
            aria-valuetext={band.rule} onKeyDown={key(edge)} onKeyUp={keyUp}>
            <line className="threshold-line" x1={px} x2={px} y1={-6} y2={height} />
            <rect className="threshold-handle" x={px - 6} y={-12} width={12} height={12} rx={2} />
          </g>
        );
      })}
    </g>
  );
}
