import { useEffect } from "react";
import { formatCount } from "../format/format";
import { changeMode } from "../state/mode";
import { setTheme, store, useStore } from "../state/store";
import { go, redo, save, undo } from "./actions";
import { useSteps } from "./Stepper";

export function TopBar() {
  const session = useStore((s) => s.session);
  const mode = useStore((s) => s.mode);
  const theme = useStore((s) => s.theme);
  const saveState = useStore((s) => s.save);
  // guided mode reaches Report through the steps; this shortcut follows the same rule
  const reportOpen = useSteps().find((st) => st.id === "report")?.enabled ?? false;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.key.toLowerCase() !== "z") return;
      const target = e.target as HTMLElement | null;
      if (target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA")) return;
      const s = store.get().session;
      if (!s) return;
      e.preventDefault();
      if (e.shiftKey) {
        if (s.can_redo) void redo();
      } else if (s.can_undo) void undo();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const saveText =
    saveState.status === "saving" ? "Saving…" : saveState.status === "failed" ? `Not saved — ${saveState.action ?? "try again"}` : "Saved";

  return (
    <header role="banner" className="topbar" data-testid="topbar">
      <button type="button" className="brand" onClick={() => go("home")} data-testid="brand">
        Event Classifier Workbench
      </button>
      <div className="topbar-session" aria-live="polite">
        {session ? (
          <>
            <span data-testid="topbar-dataset">
              <strong>{session.dataset_name}</strong> · {formatCount(session.rows)} rows
            </span>
            <span data-testid="topbar-split">
              Split {session.split_version === null ? "not confirmed" : `v${session.split_version}`}
            </span>
            <span data-testid="topbar-seed">Seed {session.seed}</span>
          </>
        ) : (
          <span className="muted" data-testid="topbar-dataset">No dataset loaded</span>
        )}
      </div>
      <div className="topbar-actions">
        <span className={`save-indicator save-${saveState.status}`} data-testid="save-indicator" role="status"
          title={session ? saveText : undefined}>
          {session ? saveText : ""}
        </span>
        <button type="button" data-testid="btn-undo" disabled={!session?.can_undo} onClick={() => void undo()}
          aria-keyshortcuts="Control+Z" title="Undo (Ctrl+Z)">
          Undo
        </button>
        <button type="button" data-testid="btn-redo" disabled={!session?.can_redo} onClick={() => void redo()}
          aria-keyshortcuts="Control+Shift+Z" title="Redo (Ctrl+Shift+Z)">
          Redo
        </button>
        <button type="button" data-testid="btn-save" disabled={!session} onClick={() => void save()}>
          Save
        </button>
        <button type="button" data-testid="btn-report" disabled={!reportOpen} onClick={() => go("report")}
          title={session && !reportOpen ? "Finish the steps before Report first (guided mode)." : undefined}>
          Generate report
        </button>
        <label className="switch" data-tour-id="expert-toggle">
          <input type="checkbox" role="switch" data-testid="toggle-expert" checked={mode === "expert"}
            onChange={(e) => changeMode(e.target.checked ? "expert" : "guided")} />
          Expert
        </label>
        <button type="button" data-testid="toggle-theme" aria-pressed={theme === "dark"}
          onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>
          {theme === "dark" ? "Light theme" : "Dark theme"}
        </button>
      </div>
    </header>
  );
}
