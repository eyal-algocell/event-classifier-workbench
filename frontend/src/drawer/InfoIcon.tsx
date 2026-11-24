import { store, useStore } from "../state/store";

/** ⓘ next to every metric label: opens the drawer on that catalog entry; hovering shows
 * the one-line meaning. */
export function InfoIcon({ metric, label }: { metric: string; label: string }) {
  const meaning = useStore((s) => s.catalog[metric]?.meaning);
  return (
    <button type="button" className="info" data-metric={metric} data-testid={`info-${metric}`}
      aria-label={`What is ${label}?`} title={meaning ?? label}
      onClick={() => store.set({ drawer: { open: true, metric, focus: "explain" } })}>
      ⓘ
    </button>
  );
}
