/**
 * Guided and expert modes (spec §2). The mode is a viewer preference: it is saved with
 * the session (outside undo) and in localStorage for the home screen, and switching it
 * never changes analysis state. The panel at the top of the canvas stays where it was.
 */
import type { SessionSummary } from "../api/types";
import { setMode, store, type Mode, type Store } from "./store";

interface Anchor {
  el: Element;
  top: number;
}

/** The panel at the top-left of the canvas: what the user is reading. */
export function scrollAnchor(): Anchor | null {
  const canvas = document.querySelector("[data-testid=canvas]");
  if (!canvas) return null;
  const box = canvas.getBoundingClientRect();
  const hit = document.elementFromPoint(box.left + 24, Math.max(box.top, 0) + 8);
  const el = hit?.closest(".panel[data-testid]") ?? hit?.closest("[data-testid]");
  return el && canvas.contains(el) ? { el, top: el.getBoundingClientRect().top } : null;
}

function restore(anchor: Anchor | null): void {
  if (!anchor?.el.isConnected) return;
  const drift = anchor.el.getBoundingClientRect().top - anchor.top;
  if (Math.abs(drift) < 1) return;
  const canvas = document.querySelector("[data-testid=canvas]");
  if (canvas && canvas.scrollHeight > canvas.clientHeight) canvas.scrollTop += drift;
  else window.scrollBy(0, drift);
}

export function changeMode(mode: Mode, s: Store = store): void {
  const anchor = typeof document === "undefined" ? null : scrollAnchor();
  setMode(mode, s);
  if (anchor) requestAnimationFrame(() => restore(anchor));
  if (s.get().session) {
    void s.api.put<SessionSummary>("/api/session/mode", { mode }).catch(() => undefined);
  }
}
