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

export async function loadActive(s: Store = store): Promise<void> {
  const session = await refreshSession(s);
  if (!session) {
    s.set({ dataset: null, screen: "home" });
    return;
  }
  const dataset = await s.api.get<DatasetResponse>("/api/dataset");
  let screen: Screen = "load";
  try {
    const saved = globalThis.sessionStorage?.getItem("ecw.screen") as Screen | null;
    if (saved) screen = saved;
  } catch {
    /* storage may be unavailable */
  }
  s.set({ dataset, screen: screen === "home" ? "load" : screen });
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
    s.set({ save: { status: "saved" } });
  } catch (e) {
    const action = e instanceof Error && "action" in e ? String((e as { action: string }).action) : "Try again.";
    s.set({ save: { status: "failed", action } });
  }
}
