/**
 * "Show me" (spec §13.1): the app performs a step's action through the same event path a
 * user's input takes: a click event on the element, an input or change event from the
 * native value setter, key events on the focused element. React handles these exactly as
 * it handles the user's own, so the walkthrough exercises the real screen.
 */
import { go, openSynthetic } from "../app/actions";
import { store as defaultStore, type Store } from "../state/store";
import type { TourAction } from "./types";

export function findTarget(target: string, root: ParentNode = document): HTMLElement | SVGElement | null {
  return root.querySelector<HTMLElement | SVGElement>(`[data-tour-id="${CSS.escape(target)}"]`);
}

function within<T extends Element>(el: Element, selector: string): T | null {
  return el.matches(selector) ? (el as T) : el.querySelector<T>(selector);
}

function setNative(el: HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement, value: string): void {
  const proto = Object.getPrototypeOf(el) as object;
  const setter = Object.getOwnPropertyDescriptor(proto, "value")?.set;
  if (setter) setter.call(el, value);
  else el.value = value;
}

function keyEvent(type: "keydown" | "keyup", spec: string): KeyboardEvent {
  const parts = spec.split("+");
  const key = parts[parts.length - 1] ?? spec;
  const mods = new Set(parts.slice(0, -1).map((m) => m.toLowerCase()));
  return new KeyboardEvent(type, {
    key,
    bubbles: true,
    cancelable: true,
    shiftKey: mods.has("shift"),
    ctrlKey: mods.has("control") || mods.has("ctrl"),
    altKey: mods.has("alt"),
    metaKey: mods.has("meta"),
  });
}

export class TargetMissing extends Error {}

/** Perform `action` on the element tagged `target`. */
export async function runAction(action: TourAction, target: string, s: Store = defaultStore): Promise<void> {
  if (action.type === "navigate") {
    const step = findTarget(`step-${action.screen}`);
    if (step instanceof HTMLButtonElement && !step.disabled) step.click();
    else go(action.screen, s);
    return;
  }
  if (action.type === "load_dataset") {
    await openSynthetic(action.dataset, s);
    return;
  }
  const el = findTarget(target);
  if (!el) throw new TargetMissing(`nothing on screen has tour id ${target}`);
  switch (action.type) {
    case "click":
      el.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
      return;
    case "set_value": {
      const input = within<HTMLInputElement | HTMLTextAreaElement>(el, "input, textarea");
      if (!input) throw new TargetMissing(`${target} has no text field`);
      input.focus();
      setNative(input, action.value);
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.dispatchEvent(new Event("change", { bubbles: true }));
      return;
    }
    case "select": {
      const select = within<HTMLSelectElement>(el, "select");
      if (!select) throw new TargetMissing(`${target} has no list to choose from`);
      setNative(select, action.value);
      select.dispatchEvent(new Event("change", { bubbles: true }));
      return;
    }
    case "press_keys":
      el.focus();
      for (const k of action.keys) {
        el.dispatchEvent(keyEvent("keydown", k));
        el.dispatchEvent(keyEvent("keyup", k));
      }
      return;
    case "drag_threshold_to":
    case "upload_shipped":
      throw new Error(`${action.type} is not available yet`);
  }
}
