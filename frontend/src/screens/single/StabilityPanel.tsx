import { scaleLinear } from "d3-scale";
import { useEffect, useRef, useState } from "react";
import { ApiError } from "../../api/client";
import { ErrorState, InlineProgress } from "../../app/states";
import { AxisBottom, AxisLeft } from "../../charts/Axis";
import { Frame } from "../../charts/Frame";
import { formatRate, formatSig3, formatThreshold } from "../../format/format";
import { store, useStore } from "../../state/store";
import type { Uncertainty } from "./data";

interface Task {
  task_id: string;
  status: "queued" | "running" | "done" | "cancelled" | "failed";
  progress: number;
  result?: Uncertainty;
  error?: string;
}

const num = (v: number | string | null) =>
  v === null ? "—" : typeof v === "string" ? (v === "inf" ? "∞" : "−∞") : formatThreshold(v);

export function StabilityPanel({ feature, base, onRefined, paucAlpha, refreshing = false }: {
  feature: string; base: Uncertainty | null; onRefined: (u: Uncertainty) => void; paucAlpha: number;
  /** Showing the result from before the last commit while the new one is computed. */
  refreshing?: boolean;
}) {
  const mode = useStore((s) => s.mode);
  const [task, setTask] = useState<Task | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const timer = useRef<number | null>(null);
  useEffect(() => () => {
    if (timer.current !== null) window.clearTimeout(timer.current);
  }, []);
  const u = base;

  const poll = (id: string) => {
    timer.current = window.setTimeout(async () => {
      try {
        const t = await store.api.get<Task>(`/api/tasks/${id}`);
        setTask(t);
        if (t.status === "done" && t.result) onRefined(t.result);
        else if (t.status === "queued" || t.status === "running") poll(id);
      } catch (e) {
        if (e instanceof ApiError) setError(e);
      }
    }, 150);
  };
  const refine = async () => {
    setError(null);
    try {
      const t = await store.api.post<Task>("/api/uncertainty", { target: { feature }, refine: true });
      setTask({ ...t, progress: 0 });
      poll(t.task_id);
    } catch (e) {
      if (e instanceof ApiError) setError(e);
    }
  };
  const cancel = async () => {
    if (!task) return;
    await store.api.del(`/api/tasks/${task.task_id}`).catch(() => undefined);
  };
  const running = task && (task.status === "queued" || task.status === "running");
  const widened = u ? Object.values(u.fixed).some((b) => b.widened) || Object.values(u.curve).some((b) => b.widened) : false;
  if (!u) return <div className="panel" data-testid="stability-panel"><InlineProgress label="Resampling (B = 200)" /></div>;
  const st = u.stability;
  const h = st.histogram;
  return (
    <div className="panel" data-testid="stability-panel" data-tour-id="stability" aria-busy={refreshing}
      data-refreshing={refreshing ? "true" : "false"}>
      <div className="row">
        <h2>Threshold stability</h2>
        <span className="badge" data-testid="stability-B">B = {u.B.toLocaleString("en-US")}</span>
        <button type="button" data-testid="refine" disabled={Boolean(running) || u.B >= 2000} onClick={() => void refine()}>
          Refine (B = 2,000)
        </button>
        {running && <InlineProgress label="Refining" value={task?.progress ?? 0} onCancel={() => void cancel()} />}
        {refreshing && !running && <InlineProgress label="Updating for the new threshold" />}
        {task?.status === "cancelled" && <span className="muted" data-testid="refine-cancelled">Refine cancelled.</span>}
      </div>
      {error && <ErrorState error={{ code: error.code, message: error.message, action: error.action }} />}
      <p className={`note ${st.verdict === "unstable" ? "warn" : "ok"}`} data-testid="stability-verdict">{st.text}</p>
      <div className="row stability-ranges">
        <span data-testid="range-threshold">95% threshold range: [{num(st.threshold_range[0])}, {num(st.threshold_range[1])}]</span>
        <span data-testid="range-tpr">TPR {formatRate(st.tpr_range[0], mode)}–{formatRate(st.tpr_range[1], mode)}</span>
        <span data-testid="range-fpr">FPR {formatRate(st.fpr_range[0], mode)}–{formatRate(st.fpr_range[1], mode)}</span>
      </div>
      {h.edges.length > 1 && (
        <Frame title="Thresholds chosen on bootstrap resamples" testId="stability-hist" height={170}
          table={{ columns: ["from", "to", "resamples"], rows: h.counts.slice(0, h.edges.length - 1).map((c, i) => [formatSig3(h.edges[i] ?? 0), formatSig3(h.edges[i + 1] ?? 0), c]) }}>
          {({ width, height }) => {
            const x = scaleLinear().domain([h.edges[0] ?? 0, h.edges[h.edges.length - 1] ?? 1]).range([0, width]);
            const y = scaleLinear().domain([0, Math.max(1, ...h.counts)]).nice().range([height, 0]);
            return (
              <>
                <AxisLeft scale={y} ticks={3} />
                <AxisBottom scale={x} height={height} />
                {h.counts.slice(0, h.edges.length - 1).map((c, i) => (
                  <rect key={i} className="stability-bar" x={x(h.edges[i] ?? 0)} y={y(c)}
                    width={Math.max(0.5, x(h.edges[i + 1] ?? 0) - x(h.edges[i] ?? 0) - 1)} height={height - y(c)} />
                ))}
              </>
            );
          }}
        </Frame>
      )}
      {mode === "expert" && (
        <p className="muted" data-testid="stability-expert">
          Resamples: {u.B.toLocaleString("en-US")} · failed resamples: {st.n_failed} · pAUC range: FPR ≤ {formatRate(paucAlpha, "guided")}
        </p>
      )}
      {widened && (
        <p className="muted footnote" data-testid="widened-footnote">
          * Some intervals were widened to include the estimate (a skewed resampling distribution).
        </p>
      )}
    </div>
  );
}
