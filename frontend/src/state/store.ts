/**
 * One shared session store (spec §10.4): every view reads the same objects, so the
 * histogram, ROC, PR, matrix, cards and status strip can never disagree. Each kind of
 * request carries a sequence number; a response older than the latest one is dropped.
 */
import { useSyncExternalStore } from "react";
import { ApiError, api as defaultApi, type Client, type Envelope } from "../api/client";
import type { DatasetResponse, SessionSummary, ThresholdResult } from "../api/types";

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
  drawer: { open: boolean; metric: string | null };
  save: { status: SaveStatus; action?: string };
  loading: Record<string, boolean>;
  errors: Record<string, Envelope | undefined>;
  /** Bumped whenever the session changes (undo, redo, mapping, split…): views refetch. */
  epoch: number;
}

type Listener = () => void;

export interface Store {
  get(): AppState;
  set(patch: Partial<AppState> | ((s: AppState) => Partial<AppState>)): void;
  subscribe(l: Listener): () => void;
  /** Run a request; resolves with its result only if no newer request of `kind` started. */
  latest<T>(kind: string, run: () => Promise<T>): Promise<T | undefined>;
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
    save: { status: "saved" },
    loading: {},
    errors: {},
    epoch: 0,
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

/** Ask the server for a threshold result; every view reads `state.threshold`. */
export async function setThreshold(
  req: ThresholdRequest,
  opts: { commit?: boolean } = {},
  s: Store = store,
): Promise<ThresholdResult | undefined> {
  s.set({ thresholdRequest: req });
  const commit = opts.commit ?? false;
  const body = commit ? { ...req, commit: true, revision: s.get().session?.revision ?? 0 } : req;
  const result = await s.latest("threshold", () => s.api.post<ThresholdResult>("/api/threshold", body));
  if (result) {
    s.set((st) => ({
      threshold: result,
      session: st.session ? { ...st.session, revision: result.revision, can_undo: commit ? true : st.session.can_undo } : st.session,
    }));
  }
  return result;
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
