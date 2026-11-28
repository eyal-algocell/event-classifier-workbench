/**
 * The walkthrough's control flow (spec §13.1; M11-T04). The server decides when a step is
 * done: the runner sends the step, the user's answer and what only the screen knows (its
 * name and open feature), and advances only on the server's "passed". "Show me" performs
 * the step's action first; "Let me do it" performs nothing and waits for the user.
 */
import { go, loadActive } from "../app/actions";
import { setMode, store as defaultStore, type Mode, type Store } from "../state/store";
import { runAction } from "./actions";
import type { CheckResult, TourAction, TourMode, TourProgress, TourStep, TourState, Tutorial, TutorialList } from "./types";

interface Run {
  progress: TourProgress;
  tutorial: Tutorial;
}

export type Dispatch = (action: TourAction, target: string, s: Store) => Promise<void>;

const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

export function currentStep(t: TourState): TourStep | null {
  return t.tutorial.steps[t.progress.step] ?? null;
}

const MODE_BEFORE = "ecw.mode-before-tour";

/** Tutorials are written for guided mode (its acknowledgements, its linear steps): switch
 * to it for the run and remember the user's own mode, also across a reload. */
function enterGuided(s: Store): void {
  try {
    if (globalThis.localStorage?.getItem(MODE_BEFORE) === null) globalThis.localStorage?.setItem(MODE_BEFORE, s.get().mode);
  } catch {
    /* storage may be unavailable */
  }
  setMode("guided", s);
}

function restoreMode(s: Store): void {
  try {
    const before = globalThis.localStorage?.getItem(MODE_BEFORE);
    globalThis.localStorage?.removeItem(MODE_BEFORE);
    if (before === "guided" || before === "expert") setMode(before as Mode, s);
  } catch {
    /* storage may be unavailable */
  }
}

/** The run ended on the server (the user opened their own session or file): drop the
 * overlay and give back the user's mode. Progress stays; Home offers to resume. */
export function endTourLocally(s: Store = defaultStore): void {
  if (s.get().tour) s.set({ tour: null });
  restoreMode(s);
}

async function enter(run: Run, s: Store): Promise<void> {
  enterGuided(s);
  s.set({ tourOffer: false, tourFinished: null });
  await loadActive(s); // the sandbox session is now the active one (it takes the guided mode)
  go(run.progress.screen ?? "load", s);
  // the overlay last: once it shows, the session and screen are in place (a click made
  // after it appears is never overridden by the navigation above)
  s.set({ tour: { tutorial: run.tutorial, progress: run.progress, busy: false, feedback: null } });
}

export async function startTour(id: string, mode: TourMode = "show_me", s: Store = defaultStore): Promise<void> {
  await enter(await s.api.post<Run>(`/api/tutorials/${id}/start`, { mode }), s);
}

export async function resumeTour(s: Store = defaultStore): Promise<void> {
  await enter(await s.api.post<Run>("/api/tutorials/resume"), s);
}

/** Leave the walkthrough (Esc). Progress stays on the server; Home offers to resume. */
export async function pauseTour(s: Store = defaultStore): Promise<void> {
  s.set({ tour: null });
  await s.api.post("/api/tutorials/pause");
  restoreMode(s);
  await loadActive(s);
  go("home", s);
}

/** On page load: a reload during a walkthrough puts its overlay back; otherwise, on first
 * launch, offer the walkthrough until the user starts it or says not now. */
export async function initTour(s: Store = defaultStore): Promise<void> {
  const list = await s.api.get<TutorialList>("/api/tutorials");
  if (s.get().tour) return;
  const p = list.progress;
  const session = s.get().session;
  if (p && p.session_id && session?.sandbox && p.session_id === session.session_id) {
    await resumeTour(s);
    return;
  }
  if (list.first_launch) s.set({ tourOffer: true });
}

export async function answerOffer(accepted: boolean, s: Store = defaultStore): Promise<void> {
  s.set({ tourOffer: false });
  await s.api.post("/api/tutorials/offer", { accepted });
  if (accepted) {
    const list = await s.api.get<TutorialList>("/api/tutorials");
    const first = list.tutorials.find((t) => t.core && !t.completed) ?? list.tutorials[0];
    if (first) await startTour(first.id, "show_me", s);
  }
}

function patch(s: Store, change: Partial<TourState>): void {
  const t = s.get().tour;
  if (t) s.set({ tour: { ...t, ...change } });
}

/** Ask the server whether the current step is done; advance if it is. */
export async function checkStep(s: Store = defaultStore, opts: { answer?: string; showMe?: boolean } = {}): Promise<boolean> {
  const t = s.get().tour;
  if (!t) return false;
  const step = currentStep(t);
  const st = s.get();
  const r = await s.api.post<CheckResult>("/api/tutorials/check", {
    step: t.progress.step,
    answer: opts.answer ?? null,
    show_me: opts.showMe ?? false,
    mode: t.progress.mode,
    ui: { screen: st.screen, feature: st.feature },
  });
  if (s.get().tour?.progress.step !== t.progress.step) return r.passed; // superseded
  const revealed = opts.showMe && step?.checkpoint && r.checkpoint?.answer !== undefined
    ? { question: step.checkpoint.question, answer: String(r.checkpoint.answer) } : null;
  if (r.completed) {
    // the server is back in the user's own session: show it behind the takeaway
    s.set({ tour: null, tourFinished: { title: t.tutorial.title, takeaway: t.tutorial.takeaway } });
    restoreMode(s);
    await loadActive(s);
    go("home", s);
    return true;
  }
  if (r.passed && r.progress) {
    patch(s, { progress: r.progress, feedback: revealed ? { revealed } : null });
    return true;
  }
  patch(s, {
    feedback: {
      hint: r.checkpoint && !r.checkpoint.correct ? r.checkpoint.hint : null,
      failed: r.expect.filter((e) => !e.ok).map((e) => e.path),
    },
  });
  return false;
}

/** "Show me": perform the step's action, then check until the screen has caught up. */
export async function showMe(s: Store = defaultStore, dispatch: Dispatch = runAction, tries = 40, wait = 250): Promise<boolean> {
  const t = s.get().tour;
  if (!t) return false;
  const step = currentStep(t);
  if (!step) return false;
  patch(s, { busy: true, progress: { ...t.progress, mode: "show_me" } });
  try {
    if (step.action) await dispatch(step.action, step.target, s);
    for (let i = 0; i < tries; i++) {
      if (await checkStep(s, { showMe: true })) return true;
      if (s.get().tour?.progress.step !== t.progress.step) return false;
      await sleep(wait);
    }
    return false;
  } finally {
    patch(s, { busy: false });
  }
}

/** "Let me do it": no action. The overlay checks again when the screen changes. */
export function letMeDoIt(s: Store = defaultStore): void {
  const t = s.get().tour;
  if (t) patch(s, { progress: { ...t.progress, mode: "let_me" }, feedback: null });
}
