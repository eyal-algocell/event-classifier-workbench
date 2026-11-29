/**
 * One shared session store (spec §10.4): every view reads the same objects, so the
 * histogram, ROC, PR, matrix, cards and status strip can never disagree. Each kind of
 * request carries a sequence number; a response older than the latest one is dropped.
 */
import { useSyncExternalStore } from "react";
import { ApiError, api as defaultApi, type Client, type Envelope } from "../api/client";
import type { DatasetResponse, SessionSummary, ThresholdResult } from "../api/types";
import type { TourState } from "../tour/types";

export type Screen = "home" | "load" | "profile" | "single" | "split" | "combine" | "report";
export type Mode = "guided" | "expert";
export type Theme = "light" | "dark";
export type SaveStatus = "saved" | "saving" | "failed";

export interface ThresholdRequest {
  feature: string;
  criterion: string;
  params?: Record<string, unknown>;
  index?: number;
  value?: number;
  direction_mode?: "auto" | "upper" | "lower";
}

export interface UiWarning {
  key: string;
  text: string;
  /** What the warning is about, e.g. "precision" or "AUC of f1". */
  about: string;
}

export interface AppState {
  screen: Screen;
  session: SessionSummary | null;
  dataset: DatasetResponse | null;
  mode: Mode;
  theme: Theme;
  feature: string | null;
  form: "threshold" | "band";
  part: string | null;
  model: string | null;
  threshold: ThresholdResult | null;
  thresholdRequest: ThresholdRequest | null;
  banner: (Envelope & { kind: "stale" | "error" }) | null;
  drawer: { open: boolean; metric: string | null; focus?: "explain" | "warnings" };
  /** Catalog entries (metrics.yaml) for hover meanings and the drawer. */
  catalog: Record<string, { name: string; meaning: string; aliases?: string[] }>;
  /** Contextual warnings registered by the visible views, by source. */
  warnings: Record<string, UiWarning[]>;
  /** Opening the active session when the page loads (spec §10.4 loading and error states). */
  startup: { status: "loading" | "ready" | "failed"; error?: Envelope };
  /** Steps finished with "Next", per session id (spec §10.1 step states). */
  completed: Record<string, Screen[]>;
  save: { status: SaveStatus; action?: string };
  loading: Record<string, boolean>;
  errors: Record<string, Envelope | undefined>;
  /** Bumped whenever the session changes (undo, redo, mapping, split…): views refetch. */
  epoch: number;
  /** The running walkthrough (spec §13.1), or null. */
  tour: TourState | null;
  /** The first-launch offer of the walkthrough is showing. */
  tourOffer: boolean;
  /** A walkthrough just finished: its takeaway is shown once. */
  tourFinished: { title: string; takeaway: string } | null;
}

type Listener = () => void;

export interface Store {
  get(): AppState;
  set(patch: Partial<AppState> | ((s: AppState) => Partial<AppState>)): void;
  subscribe(l: Listener): () => void;
  /** Run a request; resolves with its result only if no newer request of `kind` started. */
  latest<T>(kind: string, run: () => Promise<T>): Promise<T | undefined>;
  /** Claim the newest position for `kind` without a tracked request (commits). */
  ticket(kind: string): number;
  isLatest(kind: string, ticket: number): boolean;
  /** Session writes sent and not yet answered (the autosave indicator's count). */
  pendingWrites(): number;
  api: Client;
}

const readLocal = <T extends string>(key: string, allowed: readonly T[], fallback: T): T => {
  try {
    const v = globalThis.localStorage?.getItem(key);
    return v !== null && v !== undefined && (allowed as readonly string[]).includes(v) ? (v as T) : fallback;
  } catch {
    return fallback;
  }
};

export function initialState(): AppState {
  return {
    screen: "home",
    session: null,
    dataset: null,
    mode: readLocal<Mode>("ecw.mode", ["guided", "expert"], "guided"),
    theme: readLocal<Theme>("ecw.theme", ["light", "dark"], "light"),
    feature: null,
    form: "threshold",
    part: null,
    model: null,
    threshold: null,
    thresholdRequest: null,
    banner: null,
    drawer: { open: false, metric: null },
    catalog: {},
    warnings: {},
    completed: readCompleted(),
    startup: { status: "loading" },
    save: { status: "saved" },
    loading: {},
    errors: {},
    epoch: 0,
    tour: null,
    tourOffer: false,
    tourFinished: null,
  };
}

export function createStore(client: Client = defaultApi, init: AppState = initialState()): Store {
  let state = init;
  const listeners = new Set<Listener>();
  const seq = new Map<string, number>();
  const store: Store = {
    api: client,
    get: () => state,
    set(patch) {
      const p = typeof patch === "function" ? patch(state) : patch;
      state = { ...state, ...p };
      for (const l of listeners) l();
    },
    subscribe(l) {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    ticket(kind) {
      const n = (seq.get(kind) ?? 0) + 1;
      seq.set(kind, n);
      // a superseded request never clears its own loading flag: the commit takes it over
      if (state.loading[kind]) store.set((s) => ({ loading: { ...s.loading, [kind]: false } }));
      return n;
    },
    isLatest(kind, ticket) {
      return seq.get(kind) === ticket;
    },
    pendingWrites: () => 0,
    async latest<T>(kind: string, run: () => Promise<T>) {
      const n = (seq.get(kind) ?? 0) + 1;
      seq.set(kind, n);
      store.set((s) => ({ loading: { ...s.loading, [kind]: true }, errors: { ...s.errors, [kind]: undefined } }));
      try {
        const out = await run();
        if (seq.get(kind) !== n) return undefined; // a newer request owns this kind
        store.set((s) => ({ loading: { ...s.loading, [kind]: false } }));
        return out;
      } catch (e) {
        if (seq.get(kind) !== n) return undefined;
        store.set((s) => ({ loading: { ...s.loading, [kind]: false } }));
        if (e instanceof ApiError && e.status === 409 && e.code === "stale_revision") {
          store.set({ banner: { kind: "stale", code: e.code, message: "Session changed elsewhere. Reload to continue.", action: e.action } });
        } else if (e instanceof ApiError) {
          store.set((s) => ({ errors: { ...s.errors, [kind]: { code: e.code, message: e.message, action: e.action } } }));
        }
        throw e;
      }
    },
  };
  // Autosave indicator (spec §10.4): every commit is written at once by the server.
  let inFlight = 0;
  store.pendingWrites = () => inFlight;
  client.observeWrites((e) => {
    if (e.phase === "start") {
      inFlight += 1;
      if (state.save.status !== "failed") store.set({ save: { status: "saving" } });
      return;
    }
    if (e.commit) inFlight = Math.max(0, inFlight - 1);
    if (e.saveFailed) store.set({ save: { status: "failed", action: e.saveFailed.action } });
    else if (e.ok) {
      if (inFlight === 0) store.set({ save: { status: "saved" } });
    } else if (inFlight === 0 && state.save.status === "saving") store.set({ save: { status: "saved" } });
  });
  return store;
}

export const store = createStore();

export function useStore<T>(select: (s: AppState) => T, s: Store = store): T {
  return useSyncExternalStore(s.subscribe, () => select(s.get()), () => select(s.get()));
}

// --- actions --------------------------------------------------------------------------

export async function refreshSession(s: Store = store): Promise<SessionSummary | null> {
  try {
    const session = await s.api.get<SessionSummary>("/api/session");
    const prev = s.get().session;
    // a new session takes the current mode (an opened one has already set it, see Home)
    if (session.session_id !== prev?.session_id && session.mode !== s.get().mode) {
      void s.api.put("/api/session/mode", { mode: s.get().mode }).catch(() => undefined);
    }
    const st0 = s.get();
    const leftovers = st0.feature !== null || st0.threshold !== null || st0.model !== null;
    if (prev ? session.session_id !== prev.session_id : leftovers) {
      // another session (also after a spell with none, e.g. a finished walkthrough):
      // nothing of the previous analysis may stay on screen
      s.set((st) => ({ feature: null, threshold: null, thresholdRequest: null, form: "threshold", model: null, part: null, epoch: st.epoch + 1 }));
    }
    s.set({ session });
    return session;
  } catch (e) {
    if (e instanceof ApiError && e.code === "no_session") {
      s.set({ session: null });
      return null;
    }
    throw e;
  }
}

let commitChain: Promise<unknown> = Promise.resolve();

/** Run commits one after another, each with the revision current when it is sent, so a
 * burst of commits (key repeat, quick clicks) never trips the stale-revision guard. */
function revisionOf(out: unknown): number | null {
  if (typeof out !== "object" || out === null) return null;
  const o = out as { revision?: unknown; session?: { revision?: unknown } };
  if (typeof o.revision === "number") return o.revision;
  if (typeof o.session?.revision === "number") return o.session.revision;
  return null;
}

export function serialCommit<T>(run: (revision: number) => Promise<T>, s: Store = store): Promise<T> {
  // The new revision is recorded before the queue moves on, so the next queued commit
  // never goes out with the revision this one replaced.
  const step = async () => {
    const out = await run(s.get().session?.revision ?? 0);
    const revision = revisionOf(out);
    if (revision === null) await refreshSession(s);
    else s.set((st) => ({ session: st.session ? { ...st.session, revision: Math.max(st.session.revision, revision) } : st.session }));
    return out;
  };
  const next = commitChain.then(step).catch((e: unknown) => {
    if (e instanceof ApiError && e.status === 409 && e.code === "stale_revision") {
      s.set({ banner: { kind: "stale", code: e.code, message: "Session changed elsewhere. Reload to continue.", action: e.action } });
    }
    throw e;
  });
  commitChain = next.catch(() => undefined);
  return next;
}

/** Ask the server for a threshold result; every view reads `state.threshold`. */
export async function setThreshold(
  req: ThresholdRequest,
  opts: { commit?: boolean } = {},
  s: Store = store,
): Promise<ThresholdResult | undefined> {
  s.set({ thresholdRequest: req });
  if (!(opts.commit ?? false)) {
    const moved = await s.latest("threshold", () => s.api.post<ThresholdResult>("/api/threshold", req));
    if (moved) s.set({ threshold: moved });
    return moved;
  }
  // A commit always records the new revision, even if newer moves have started since;
  // its result is shown only if nothing newer was asked for in the meantime.
  const ticket = s.ticket("threshold");
  const result = await serialCommit((revision) =>
    s.api.post<ThresholdResult>("/api/threshold", { ...req, commit: true, revision }), s);
  s.set((st) => ({
    session: st.session ? { ...st.session, revision: result.revision, can_undo: true } : st.session,
    ...(s.isLatest("threshold", ticket) ? { threshold: result } : {}),
  }));
  return result;
}

function readCompleted(): Record<string, Screen[]> {
  try {
    const raw = globalThis.localStorage?.getItem("ecw.completed");
    const parsed: unknown = raw ? JSON.parse(raw) : {};
    return parsed && typeof parsed === "object" ? (parsed as Record<string, Screen[]>) : {};
  } catch {
    return {};
  }
}

export function markCompleted(step: Screen, s: Store = store): void {
  const sid = s.get().session?.session_id;
  if (!sid) return;
  const done = s.get().completed[sid] ?? [];
  if (done.includes(step)) return;
  const completed = { ...s.get().completed, [sid]: [...done, step] };
  try {
    globalThis.localStorage?.setItem("ecw.completed", JSON.stringify(completed));
  } catch {
    /* storage may be unavailable */
  }
  s.set({ completed });
}

export function setMode(mode: Mode, s: Store = store): void {
  try {
    globalThis.localStorage?.setItem("ecw.mode", mode);
  } catch {
    /* storage may be unavailable */
  }
  s.set({ mode });
}

export function setTheme(theme: Theme, s: Store = store): void {
  try {
    globalThis.localStorage?.setItem("ecw.theme", theme);
  } catch {
    /* storage may be unavailable */
  }
  s.set({ theme });
}
