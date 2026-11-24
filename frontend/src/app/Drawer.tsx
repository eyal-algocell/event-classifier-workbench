import { ExplanationPanel } from "../drawer/ExplanationPanel";
import { WarningsList } from "../drawer/warnings";
import { store, useStore } from "../state/store";

/** Right drawer (spec §10.1): explanations and warnings; pinned open in guided mode. */
export function Drawer() {
  const drawer = useStore((s) => s.drawer);
  const mode = useStore((s) => s.mode);
  const pinned = mode === "guided";
  const open = pinned || drawer.open;
  return (
    <aside className={`drawer ${open ? "open" : "closed"}`} aria-label="Explanations and warnings"
      data-testid="drawer" data-pinned={pinned ? "true" : "false"}>
      <div className="drawer-head">
        {open && <h2>Explanations</h2>}
        {pinned ? (
          <span className="muted" data-testid="drawer-pinned">Pinned in guided mode</span>
        ) : (
          <button type="button" data-testid="drawer-toggle" aria-expanded={open}
            onClick={() => store.set((s) => ({ drawer: { ...s.drawer, open: !s.drawer.open } }))}>
            {open ? "Hide" : "Show explanations"}
          </button>
        )}
      </div>
      {open && (
        <div className="drawer-body stack" data-testid="drawer-body">
          {drawer.metric ? <ExplanationPanel metric={drawer.metric} /> : (
            <p className="muted">Select ⓘ next to any number to see what it means, with your data.</p>
          )}
          <WarningsList />
        </div>
      )}
    </aside>
  );
}
