/**
 * The walkthrough overlay (spec §13.1; M11-T04): one element highlighted, the rest dimmed,
 * and the step's instruction next to it, kept inside the viewport. The dimming never
 * blocks the page (pointer events pass through), so "Let me do it" uses the real screen.
 * Esc pauses; Home offers to resume.
 */
import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type FormEvent } from "react";
import { store, useStore } from "../state/store";
import { findTarget } from "./actions";
import { answerOffer, checkStep, currentStep, letMeDoIt, pauseTour, showMe } from "./TourRunner";

const GAP = 12;
const MARGIN = 8;

interface Box {
  top: number;
  left: number;
  width: number;
  height: number;
}

function sameBox(a: Box | null, b: Box | null): boolean {
  return a === b || (a !== null && b !== null && a.top === b.top && a.left === b.left && a.width === b.width && a.height === b.height);
}

/** Where the card goes: below the target, else above, else beside it; always on screen. */
export function placeCard(target: Box | null, card: { width: number; height: number }, view: { width: number; height: number }): { top: number; left: number } {
  const clampLeft = (x: number) => Math.max(MARGIN, Math.min(x, view.width - card.width - MARGIN));
  const clampTop = (y: number) => Math.max(MARGIN, Math.min(y, view.height - card.height - MARGIN));
  if (!target) return { top: clampTop((view.height - card.height) / 2), left: clampLeft((view.width - card.width) / 2) };
  const below = target.top + target.height + GAP;
  if (below + card.height <= view.height - MARGIN) return { top: below, left: clampLeft(target.left) };
  const above = target.top - GAP - card.height;
  if (above >= MARGIN) return { top: above, left: clampLeft(target.left) };
  const right = target.left + target.width + GAP;
  if (right + card.width <= view.width - MARGIN) return { top: clampTop(target.top), left: right };
  return { top: clampTop(view.height - card.height - MARGIN), left: clampLeft(target.left) };
}

function useTargetBox(target: string | null, step: number): Box | null {
  const [box, setBox] = useState<Box | null>(null);
  useEffect(() => {
    if (!target) return;
    let scrolled = false;
    const measure = () => {
      const el = findTarget(target);
      if (!el) {
        setBox((b) => (b === null ? b : null));
        return;
      }
      if (!scrolled) {
        scrolled = true;
        el.scrollIntoView?.({ block: "center", inline: "nearest" });
      }
      const r = el.getBoundingClientRect();
      const next = { top: r.top, left: r.left, width: r.width, height: r.height };
      setBox((b) => (sameBox(b, next) ? b : next));
    };
    measure();
    const timer = window.setInterval(measure, 150);
    window.addEventListener("resize", measure);
    window.addEventListener("scroll", measure, true);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("resize", measure);
      window.removeEventListener("scroll", measure, true);
    };
  }, [target, step]);
  return target ? box : null;
}

function Dim({ box }: { box: Box | null }) {
  if (!box) return <div className="tour-dim" style={{ inset: 0 }} aria-hidden="true" />;
  const pad = 4;
  const t = box.top - pad;
  const l = box.left - pad;
  const w = box.width + 2 * pad;
  const h = box.height + 2 * pad;
  const parts: CSSProperties[] = [
    { top: 0, left: 0, right: 0, height: Math.max(0, t) },
    { top: t + h, left: 0, right: 0, bottom: 0 },
    { top: t, left: 0, width: Math.max(0, l), height: h },
    { top: t, left: l + w, right: 0, height: h },
  ];
  return (
    <>
      {parts.map((style, i) => <div key={i} className="tour-dim" style={style} aria-hidden="true" />)}
      <div className="tour-highlight" data-testid="tour-highlight" aria-hidden="true" style={{ top: t, left: l, width: w, height: h }} />
    </>
  );
}

function TourCard() {
  const tour = useStore((s) => s.tour);
  const screen = useStore((s) => s.screen);
  const feature = useStore((s) => s.feature);
  const revision = useStore((s) => s.session?.revision);
  const epoch = useStore((s) => s.epoch);
  const step = tour ? currentStep(tour) : null;
  const index = tour?.progress.step ?? 0;
  const box = useTargetBox(step?.target ?? null, index);
  const card = useRef<HTMLDivElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const [pos, setPos] = useState<{ top: number; left: number }>({ top: MARGIN, left: MARGIN });
  // the typed answer belongs to its step: a new step starts empty
  const [typed, setTyped] = useState<{ step: number; text: string }>({ step: -1, text: "" });
  const answer = typed.step === index ? typed.text : "";

  // the card's size depends on its content (feedback, a checkpoint), so place it again
  // whenever the step, its feedback or the target moves
  useLayoutEffect(() => {
    const el = card.current;
    if (!el) return;
    const next = placeCard(box, { width: el.offsetWidth, height: el.offsetHeight }, { width: window.innerWidth, height: window.innerHeight });
    setPos((p) => (p.top === next.top && p.left === next.left ? p : next));
  }, [box, index, tour?.feedback, tour?.busy]);

  // a new step: bring keyboard focus to the card
  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
  }, [index, tour?.tutorial.id]);

  // "Let me do it": check again whenever the screen changes (debounced)
  const letMe = tour?.progress.mode === "let_me" && step !== null && !step.checkpoint && step.expect.length > 0;
  useEffect(() => {
    if (!letMe) return;
    const t = window.setTimeout(() => void checkStep().catch(() => undefined), 400);
    return () => window.clearTimeout(t);
  }, [letMe, index, screen, feature, revision, epoch]);

  if (!tour || !step) return null;
  const total = tour.tutorial.steps.length;
  const fb = tour.feedback;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    void checkStep(undefined, { answer }).catch(() => undefined);
  };
  return (
    <>
      <Dim box={box} />
      <div ref={card} className="tour-card panel" role="dialog" aria-modal="false" aria-labelledby="tour-title"
        aria-describedby="tour-instruction" data-testid="tour-card" style={{ top: pos.top, left: pos.left }}>
        <div className="row tour-head">
          <h2 id="tour-title" ref={heading} tabIndex={-1}>{tour.tutorial.title}</h2>
          <span className="muted" data-testid="tour-step-count">Step {index + 1} of {total}</span>
        </div>
        {fb?.revealed && (
          <p className="note ok" data-testid="tour-revealed">
            {fb.revealed.question} <strong>{fb.revealed.answer}</strong>
          </p>
        )}
        <p id="tour-instruction" data-testid="tour-instruction" aria-live="polite">{step.instruction}</p>
        {!box && <p className="muted" data-testid="tour-target-missing">The highlighted part is not on this screen yet.</p>}
        {step.checkpoint && (
          <form className="stack tour-checkpoint" onSubmit={submit}>
            <label htmlFor="tour-answer">{step.checkpoint.question}</label>
            <div className="row">
              <input id="tour-answer" data-testid="tour-answer-input" value={answer} autoComplete="off"
                onChange={(e) => setTyped({ step: index, text: e.target.value })} />
              <button type="submit" className="primary" data-testid="tour-answer-submit" disabled={tour.busy}>Answer</button>
            </div>
          </form>
        )}
        {fb?.hint && (
          <p className="note warn" role="status" data-testid="tour-hint">Not quite. {fb.hint}</p>
        )}
        {!step.checkpoint && fb?.failed && fb.failed.length > 0 && tour.progress.mode === "let_me" && (
          <p className="muted" role="status" data-testid="tour-not-yet">Not done yet: the step is checked again as you work.</p>
        )}
        <div className="row tour-actions">
          <button type="button" data-testid="tour-show-me" disabled={tour.busy}
            onClick={() => void showMe().catch(() => undefined)}>Show me</button>
          {!step.checkpoint && (
            tour.progress.mode === "let_me" ? (
              <button type="button" data-testid="tour-check" disabled={tour.busy}
                onClick={() => void checkStep().catch(() => undefined)}>Check</button>
            ) : (
              <button type="button" data-testid="tour-let-me" disabled={tour.busy} onClick={() => letMeDoIt()}>Let me do it</button>
            )
          )}
          <button type="button" className="link" data-testid="tour-pause" onClick={() => void pauseTour().catch(() => undefined)}>
            Pause (Esc)
          </button>
        </div>
      </div>
    </>
  );
}

function Offer() {
  return (
    <div className="tour-card panel tour-center" role="dialog" aria-modal="false" aria-labelledby="tour-offer-title" data-testid="tour-offer">
      <h2 id="tour-offer-title">New to the workbench?</h2>
      <p>A short walkthrough on practice data shows how to choose and defend a threshold. The core path takes about 45 minutes, and you can stop any time.</p>
      <div className="row">
        <button type="button" className="primary" data-testid="tour-offer-start" onClick={() => void answerOffer(true).catch(() => undefined)}>
          Start walkthrough
        </button>
        <button type="button" data-testid="tour-offer-dismiss" onClick={() => void answerOffer(false).catch(() => undefined)}>Not now</button>
      </div>
    </div>
  );
}

function Finished({ title, takeaway, onClose }: { title: string; takeaway: string; onClose: () => void }) {
  return (
    <div className="tour-card panel tour-center" role="dialog" aria-modal="false" aria-labelledby="tour-done-title" data-testid="tour-finished">
      <h2 id="tour-done-title">{title}: done</h2>
      <p>{takeaway}</p>
      <button type="button" className="primary" data-testid="tour-finished-close" onClick={onClose}>Close</button>
    </div>
  );
}

export function TourOverlay() {
  const running = useStore((s) => s.tour !== null);
  const offer = useStore((s) => s.tourOffer);
  const finished = useStore((s) => s.tourFinished);
  useEffect(() => {
    if (!running) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      // Esc in a field or list belongs to that control (clear, close the list)
      const t = e.target;
      if (t instanceof HTMLElement && (t.closest("input, textarea, select") || t.isContentEditable)) return;
      void pauseTour().catch(() => undefined);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [running]);
  if (running) return <TourCard />;
  if (finished) return <Finished {...finished} onClose={() => store.set({ tourFinished: null })} />;
  if (offer) return <Offer />;
  return null;
}

