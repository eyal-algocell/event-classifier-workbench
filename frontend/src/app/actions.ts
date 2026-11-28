/** Session-level actions shared by the top bar and keyboard shortcuts. */
import type { DatasetResponse, SessionSummary } from "../api/types";
import { ApiError } from "../api/client";
import { refreshSession, serialCommit, store, type AppState, type Screen, type Store } from "../state/store";

export function go(screen: Screen, s: Store = store): void {
  try {
    globalThis.sessionStorage?.setItem("ecw.screen", screen);
  } catch {
    /* storage may be unavailable */
  }
  s.set({ screen });
}

/** Anything that changes the session invalidates every derived view. */
export function bump(s: Store = store): void {
  s.set((st) => ({ epoch: st.epoch + 1, threshold: null }));
}

export async function loadCatalog(s: Store = store): Promise<void> {
  const catalog = await s.api.get<AppState["catalog"]>("/api/catalog");
  s.set({ catalog });
}

function savedScreen(): Screen | null {
  try {
    return globalThis.sessionStorage?.getItem("ecw.screen") as Screen | null;
  } catch {
    return null; // storage may be unavailable
  }
}

/** Open the active session on page load. A failure is shown with its action and a Retry,
 * never swallowed; with no session, a tab keeps its screen and shows that screen's empty
 * state (what to load first). */
export async function loadActive(s: Store = store): Promise<void> {
  s.set({ startup: { status: "loading" } });
  const before = s.get().screen;
  // a step the user picked while the session was opening wins over the restored one
  const chosen = (fallback: Screen): Screen => (s.get().screen !== before ? s.get().screen : fallback);
  try {
    const session = await refreshSession(s);
    const saved = savedScreen();
    if (!session) {
      s.set({ dataset: null, screen: chosen(saved ?? "home"), startup: { status: "ready" } });
      return;
    }
    const dataset = await s.api.get<DatasetResponse>("/api/dataset");
    const screen = saved && saved !== "home" ? saved : "load";
    s.set({ dataset, screen: chosen(screen), startup: { status: "ready" } });
  } catch (e) {
    const error = e instanceof ApiError ? { code: e.code, message: e.message, action: e.action }
      : { code: "network", message: "The workbench server did not answer.", action: "Check that ecw serve is still running, then retry." };
    s.set({ startup: { status: "failed", error } });
  }
}

/** Load a synthetic dataset as a new session and open it on the Load screen (Home, and a
 * walkthrough's "Show me"; during a walkthrough the server keeps it in the sandbox). */
export async function openSynthetic(id: string, s: Store = store): Promise<void> {
  const dataset = await s.api.post<DatasetResponse>("/api/dataset/synthetic", { id });
  s.set({ dataset });
  await loadActive(s);
  go("load", s);
}

/** Undo/redo queue behind other commits; each records its revision before the next is
 * sent, so a held Ctrl+Z steps back one change per press and never goes out stale. */
async function step(op: "undo" | "redo", s: Store): Promise<void> {
  try {
    await serialCommit(async (revision) => {
      const session = await s.api.post<SessionSummary>(`/api/session/${op}`, { revision });
      s.set({ session });
      bump(s);
    }, s);
  } catch (e) {
    // a press queued past the end of history: nothing left to step
    if (!(e instanceof ApiError && e.code === `nothing_to_${op}`)) throw e;
  }
}

export const undo = (s: Store = store) => step("undo", s);
export const redo = (s: Store = store) => step("redo", s);

export async function save(s: Store = store): Promise<void> {
  s.set({ save: { status: "saving" } });
  try {
    await s.api.post("/api/session/save");
    // a change still on its way is not saved yet: the write observer reports it
    if (s.pendingWrites() === 0) s.set({ save: { status: "saved" } });
  } catch (e) {
    const action = e instanceof Error && "action" in e ? String((e as { action: string }).action) : "Try again.";
    s.set({ save: { status: "failed", action } });
  }
}
