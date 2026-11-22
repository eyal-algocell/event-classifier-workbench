import { store, useStore } from "../state/store";

export function Drawer() {
  const drawer = useStore((s) => s.drawer);
  return (
    <aside className={`drawer ${drawer.open ? "open" : "closed"}`} aria-label="Explanations and warnings"
      data-testid="drawer">
      <div className="drawer-head">
        {drawer.open && <h2>Explanations</h2>}
        <button type="button" data-testid="drawer-toggle" aria-expanded={drawer.open}
          onClick={() => store.set((s) => ({ drawer: { ...s.drawer, open: !s.drawer.open } }))}>
          {drawer.open ? "Hide" : "Show explanations"}
        </button>
      </div>
      {drawer.open && <div className="drawer-body" data-testid="drawer-body" />}
    </aside>
  );
}
