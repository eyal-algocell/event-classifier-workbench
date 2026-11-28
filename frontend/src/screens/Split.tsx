import { scaleLinear } from "d3-scale";
import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { ApiError } from "../api/client";
import type { SessionSummary } from "../api/types";
import { bump, go } from "../app/actions";
import { EmptyState, ErrorState, InlineProgress } from "../app/states";
import { AxisBottom } from "../charts/Axis";
import { Frame } from "../charts/Frame";
import { Bars } from "../charts/marks";
import { formatCount, formatRate } from "../format/format";
import { refreshSession, serialCommit, store, useStore } from "../state/store";
import { WhatItMeans } from "../drawer/warnings";
import { dividers, fromTyped, moveDivider, type Shares } from "./split/splitModel";

interface PartSummary {
  name: string;
  rows: number;
  positives: number;
  negatives: number;
  prevalence: number | null;
}

interface Check {
  key: string;
  status: "pass" | "warn" | "error" | "not_applicable";
  message: string;
}

interface Preview {
  config: { mode: string; train: number; validation: number; test: number; seed: number; k: number | null };
  parts: PartSummary[];
  feature?: string;
  histograms?: { edges: number[]; parts: { name: string; pos: number[]; neg: number[] }[] };
  checks: Check[];
  blocks_fit: boolean;
  version?: number;
}

const MODES = [
  { id: "stratified", label: "Stratified random", guided: true },
  { id: "random", label: "Random" },
  { id: "grouped", label: "Grouped (keep each group in one part)" },
  { id: "kfold", label: "k-fold cross-validation on Train + Validation" },
  { id: "time_ordered", label: "Time-ordered (planned)", planned: true },
  { id: "manual", label: "Manual (planned)", planned: true },
] as const;

const ICON: Record<Check["status"], string> = { pass: "✓", warn: "!", error: "✗", not_applicable: "–" };
const LABEL: Record<Check["status"], string> = { pass: "Pass", warn: "Warning", error: "Error", not_applicable: "Not applicable" };

export function Split() {
  const session = useStore((s) => s.session);
  const dataset = useStore((s) => s.dataset);
  const mode = useStore((s) => s.mode);
  const feature0 = useStore((s) => s.feature);
  const [shares, setShares] = useState<Shares>({ train: 60, validation: 20, test: 20 });
  const [chosenMode, setSplitMode] = useState("stratified");
  // guided shows (and sends) stratified only; an expert choice is kept for expert mode
  const splitMode = mode === "guided" ? "stratified" : chosenMode;
  const [k, setK] = useState(5);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const features = Object.entries(dataset?.mapping?.roles ?? {}).filter(([, r]) => r === "feature").map(([c]) => c);
  const [feature, setFeature] = useState<string | null>(feature0);
  const shownFeature = feature ?? features[0] ?? null;
  const hasGroup = Object.values(dataset?.mapping?.roles ?? {}).includes("group");
  const [typed, setTyped] = useState<string[] | null>(null);
  const [seedText, setSeedText] = useState("");

  const body = () => ({
    mode: splitMode === "kfold" ? "stratified" : splitMode,
    proportions: [shares.train, shares.validation, shares.test],
    ...(splitMode === "kfold" ? { k } : {}),
    ...(shownFeature ? { feature: shownFeature } : {}),
  });
  const epoch = useStore((s) => s.epoch);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!session) return;
    let live = true;
    store.latest("split-preview", () => store.api.post<Preview>("/api/split", { ...body(), preview: true }))
      .then((p) => {
        if (live && p) {
          setPreview(p);
          setError(null);
        }
      })
      .catch((e: unknown) => live && e instanceof ApiError && setError(e));
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- body() reads these
  }, [shares, splitMode, k, shownFeature, session?.seed, epoch, attempt]);

  if (!session) {
    return <EmptyState title="No dataset yet" text="Load a dataset before splitting it into Train, Validation and Test."
      action={{ label: "Load a file", onClick: () => go("load") }} />;
  }

  const confirm = async () => {
    setBusy("Confirming the split");
    try {
      await serialCommit((revision) => store.api.post<Preview>("/api/split", { ...body(), confirm: true, revision }));
      await refreshSession();
      bump();
    } catch (e) {
      if (e instanceof ApiError) setError(e);
    } finally {
      setBusy(null);
    }
  };
  const setSeed = async () => {
    const v = Number(seedText);
    if (!Number.isInteger(v) || v < 0) return;
    const s = await serialCommit((revision) => store.api.put<SessionSummary>("/api/seed", { seed: v, revision }));
    store.set({ session: s });
    setSeedText("");
  };
  const typedError = typed ? fromTyped(Number(typed[0]), Number(typed[1]), Number(typed[2])) : null;
  const modes = MODES.filter((m) => mode === "expert" || ("guided" in m && m.guided));

  return (
    <section className="stack" data-testid="screen-split" aria-labelledby="split-title">
      <div className="row">
        <h1 id="split-title">Split into Train, Validation and Test</h1>
        {session.split_version !== null && <span className="badge ok" data-testid="split-version">Confirmed split v{session.split_version}</span>}
      </div>
      <p className="muted">
        Thresholds and models are chosen on Train, compared on Validation, and Test is opened only once, at the end.
      </p>
      <WhatItMeans id="split">
        <p>
          A threshold or model always looks better on the rows it was chosen on. Validation shows how it does on new
          rows; Test is kept closed until the end so that its number is an honest estimate.
        </p>
      </WhatItMeans>
      <div className="panel stack">
        <div className="row">
          <label htmlFor="split-mode">Split method</label>
          {mode === "guided" ? (
            <span data-testid="split-mode-guided">Stratified random (keeps the share of true events equal in every part)</span>
          ) : (
            <select id="split-mode" data-testid="split-mode" value={chosenMode} onChange={(e) => setSplitMode(e.target.value)}>
              {modes.map((m) => (
                <option key={m.id} value={m.id} disabled={"planned" in m || (m.id === "grouped" && !hasGroup)}>
                  {m.label}{m.id === "grouped" && !hasGroup ? " — map a group column first" : ""}
                </option>
              ))}
            </select>
          )}
          {splitMode === "kfold" && (
            <label className="row">k <input type="number" min={2} max={20} size={3} data-testid="split-k" value={k}
              onChange={(e) => setK(Math.max(2, Number(e.target.value) || 2))} /></label>
          )}
          <span data-testid="split-seed">Seed {session.seed}</span>
          <input type="text" inputMode="numeric" size={10} aria-label="New seed" data-testid="seed-input"
            placeholder="new seed" value={seedText} onChange={(e) => setSeedText(e.target.value)} />
          <button type="button" data-testid="seed-set" onClick={() => void setSeed()}>Set seed</button>
        </div>
        <SplitBar shares={shares} onChange={setShares} preview={preview} />
        <div className="row" data-testid="typed-shares">
          <span>Or type the shares:</span>
          {(["Train", "Validation", "Test"] as const).map((name, i) => (
            <label key={name} className="row">
              {name}
              <input type="text" inputMode="decimal" size={4} data-testid={`typed-${name.toLowerCase()}`}
                value={typed ? typed[i] : String([shares.train, shares.validation, shares.test][i])}
                onChange={(e) => {
                  const next = typed ? [...typed] : [String(shares.train), String(shares.validation), String(shares.test)];
                  next[i] = e.target.value;
                  setTyped(next);
                  const parsed = fromTyped(Number(next[0]), Number(next[1]), Number(next[2]));
                  if (typeof parsed !== "string") setShares(parsed);
                }} />
            </label>
          ))}
          {typeof typedError === "string" && <span className="field-error" role="alert">{typedError}</span>}
        </div>
      </div>
      {error && <ErrorState error={{ code: error.code, message: error.message, action: error.action }}
        onRetry={() => { setError(null); setAttempt((n) => n + 1); }} />}
      {!preview && !error && <InlineProgress label="Previewing the split" />}
      {preview && (
        <div className="chart-grid">
          <Checklist checks={preview.checks} />
          <PartHistograms preview={preview} features={features} feature={shownFeature} onFeature={setFeature} />
        </div>
      )}
      <div className="row">
        <button type="button" className="primary" data-testid="confirm-split" data-tour-id="confirm-split"
          disabled={!preview || preview.blocks_fit || Boolean(busy) || typeof typedError === "string"}
          onClick={() => void confirm()}>
          Confirm split
        </button>
        {preview?.blocks_fit && <span className="field-error" data-testid="confirm-blocked">A check failed: fix it before confirming.</span>}
        {busy && <InlineProgress label={busy} />}
      </div>
    </section>
  );
}

function SplitBar({ shares, onChange, preview }: { shares: Shares; onChange: (s: Shares) => void; preview: Preview | null }) {
  const ref = useRef<HTMLDivElement>(null);
  const drag = useRef<0 | 1 | null>(null);
  const [a, b] = dividers(shares);
  const pctAt = (e: PointerEvent) => {
    const r = ref.current?.getBoundingClientRect();
    return r ? ((e.clientX - r.left) / r.width) * 100 : 0;
  };
  const key = (which: 0 | 1) => (e: KeyboardEvent<HTMLDivElement>) => {
    const pos = which === 0 ? a : b;
    const step = e.key === "ArrowRight" || e.key === "ArrowUp" ? 5 : e.key === "ArrowLeft" || e.key === "ArrowDown" ? -5 : 0;
    if (e.key === "Home") onChange(moveDivider(shares, which, 0));
    else if (e.key === "End") onChange(moveDivider(shares, which, 100));
    else if (step) onChange(moveDivider(shares, which, pos + step));
    else return;
    e.preventDefault();
  };
  const segs = [
    { name: "Train", from: 0, to: a },
    { name: "Validation", from: a, to: b },
    { name: "Test", from: b, to: 100 },
  ];
  return (
    <div className="splitbar" ref={ref} data-testid="split-bar" data-tour-id="split-bar"
      onPointerMove={(e) => {
        if (drag.current === null || e.buttons !== 1) return;
        onChange(moveDivider(shares, drag.current, pctAt(e)));
      }}
      onPointerUp={() => {
        drag.current = null;
      }}>
      {segs.map((s) => {
        const p = preview?.parts.find((x) => x.name === s.name);
        const share = p && p.rows ? p.positives / p.rows : 0;
        return (
          <div key={s.name} className={`segment seg-${s.name.toLowerCase()}`} style={{ width: `${s.to - s.from}%` }}
            data-testid={`segment-${s.name.toLowerCase()}`}>
            <strong>{s.name} {s.to - s.from}%</strong>
            <span data-testid={`segment-${s.name.toLowerCase()}-rows`}>{p ? `${formatCount(p.rows)} rows` : "…"}</span>
            <span className="minibar" aria-hidden="true">
              <span className="mini-true" style={{ width: `${share * 100}%` }} />
              <span className="mini-false" style={{ width: `${(1 - share) * 100}%` }} />
            </span>
            <span className="muted" data-testid={`segment-${s.name.toLowerCase()}-prev`}>
              {p ? `${formatRate(p.prevalence, "guided")} true` : ""}
            </span>
          </div>
        );
      })}
      {([0, 1] as const).map((which) => {
        const pos = which === 0 ? a : b;
        return (
          <div key={which} className="divider" role="slider" tabIndex={0} data-testid={`divider-${which}`}
            aria-label={which === 0 ? "Train / Validation divider" : "Validation / Test divider"}
            aria-valuemin={0} aria-valuemax={100} aria-valuenow={pos} aria-valuetext={`${pos}%`}
            style={{ left: `${pos}%` }}
            onPointerDown={(e) => {
              drag.current = which;
              (e.currentTarget.parentElement as HTMLElement | null)?.setPointerCapture(e.pointerId);
            }}
            onKeyDown={key(which)} />
        );
      })}
    </div>
  );
}

function Checklist({ checks }: { checks: Check[] }) {
  return (
    <div className="panel" data-testid="split-checklist" data-tour-id="split-checks">
      <h2>Checks</h2>
      <ul className="plain-list stack">
        {checks.map((c) => (
          <li key={c.key} className={`check check-${c.status}`} data-testid={`check-${c.key}`} data-status={c.status}>
            <span className={`badge ${c.status === "error" ? "error" : c.status === "warn" ? "warn" : c.status === "pass" ? "ok" : ""}`}>
              <span aria-hidden="true">{ICON[c.status]}</span> {LABEL[c.status]}
            </span>{" "}
            {c.message}
          </li>
        ))}
      </ul>
    </div>
  );
}

function PartHistograms({ preview, features, feature, onFeature }: {
  preview: Preview; features: string[]; feature: string | null; onFeature: (f: string) => void;
}) {
  const h = preview.histograms;
  return (
    <div className="panel" data-testid="part-histograms">
      <div className="row">
        <h2>Each part, class by class</h2>
        <select aria-label="Feature to compare" data-testid="split-feature" value={feature ?? ""}
          onChange={(e) => onFeature(e.target.value)}>
          {features.map((f) => <option key={f} value={f}>{f}</option>)}
        </select>
      </div>
      {h && (
        <div className="stack">
          {h.parts.map((p) => {
            const max = Math.max(1, ...p.pos, ...p.neg);
            return (
              <Frame key={p.name} title={`${p.name}: ${feature} by class`} height={120} testId={`part-hist-${p.name.toLowerCase()}`}
                margins={{ left: 36, bottom: 28, top: 6 }}
                table={{ columns: ["bin", "true", "false"], rows: p.pos.map((c, i) => [i, c, p.neg[i] ?? 0]) }}>
                {({ width, height }) => {
                  const x = scaleLinear().domain([h.edges[0] ?? 0, h.edges[h.edges.length - 1] ?? 1]).range([0, width]);
                  const y = scaleLinear().domain([0, max]).range([height, 0]);
                  return (
                    <>
                      <AxisBottom scale={x} height={height} ticks={4} />
                      <Bars edges={h.edges} counts={p.neg} x={x} y={y} cls="false" />
                      <Bars edges={h.edges} counts={p.pos} x={x} y={y} cls="true" />
                    </>
                  );
                }}
              </Frame>
            );
          })}
        </div>
      )}
    </div>
  );
}
