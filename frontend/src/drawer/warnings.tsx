import { useEffect, useId } from "react";
import { isAcknowledged, visibleWarnings } from "../app/Stepper";
import { refreshSession, serialCommit, store, useStore, type UiWarning } from "../state/store";

/** Register the warnings a view shows, so the drawer lists them all (spec §6.4). */
export function useWarnings(source: string, warnings: UiWarning[]): void {
  const key = JSON.stringify(warnings);
  // One slot per mounted component: two views sharing a source never overwrite or remove each other.
  const slot = `${source}:${useId()}`;
  useEffect(() => {
    store.set((s) => ({ warnings: { ...s.warnings, [slot]: JSON.parse(key) as UiWarning[] } }));
    return () => {
      store.set((s) => ({
        warnings: Object.fromEntries(Object.entries(s.warnings).filter(([k]) => k !== slot)),
      }));
    };
  }, [slot, key]);
}

/** A warning badge beside the number it concerns; clicking it opens the drawer. */
export function WarningBadge({ w }: { w: UiWarning }) {
  return (
    <button type="button" className="badge warn warning-badge" data-testid={`warning-${w.key}`}
      title={w.text} onClick={(e) => {
        e.stopPropagation(); // a badge inside a selectable row must not select the row
        store.set({ drawer: { open: true, metric: null, focus: "warnings" } });
      }}>
      ⚠ {w.text.length > 60 ? `${w.text.slice(0, 57)}…` : w.text}
    </button>
  );
}

async function acknowledge(w: UiWarning): Promise<void> {
  const step = store.get().screen;
  await serialCommit((revision) => store.api.post("/api/warnings/ack", { key: w.key, about: w.about, step, revision }));
  await refreshSession();
}

export function WarningsList() {
  const all = useStore((s) => s.warnings);
  const acked = useStore((s) => s.session?.acknowledged);
  const mode = useStore((s) => s.mode);
  const list = visibleWarnings(all);
  return (
    <section className="stack" data-testid="drawer-warnings" aria-labelledby="warnings-title">
      <h3 id="warnings-title">Warnings ({list.length})</h3>
      {list.length === 0 ? <p className="muted">Nothing to watch out for on this screen.</p> : (
        <ul className="plain-list stack">
          {list.map((w) => {
            const done = isAcknowledged(w, acked);
            return (
              <li key={`${w.key}|${w.about}`} className={`note ${done ? "" : "warn"}`} data-testid={`drawer-warning-${w.key}`}
                data-acknowledged={done ? "true" : "false"}>
                <strong>{w.about}:</strong> {w.text}
                {mode === "guided" && (
                  <label className="row ack">
                    <input type="checkbox" data-testid={`ack-warning-${w.key}`} data-tour-id="warning-ack" checked={done} disabled={done}
                      onChange={() => void acknowledge(w)} />
                    {done ? "Acknowledged" : "I understand; continue anyway"}
                  </label>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

/** "What does this mean?" panel: expanded in guided mode, collapsed in expert. */
export function WhatItMeans({ children, id }: { children: React.ReactNode; id: string }) {
  const mode = useStore((s) => s.mode);
  return (
    <details key={mode} className="panel what-means" open={mode === "guided"} data-testid={`what-means-${id}`}>
      <summary>What does this mean?</summary>
      <div className="stack">{children}</div>
    </details>
  );
}
