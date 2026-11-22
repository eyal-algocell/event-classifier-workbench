import { store } from "../state/store";

/** ⓘ next to every metric label: opens the drawer on that catalog entry. */
export function InfoIcon({ metric, label }: { metric: string; label: string }) {
  return (
    <button type="button" className="info" data-metric={metric} data-testid={`info-${metric}`}
      aria-label={`What is ${label}?`}
      onClick={() => store.set({ drawer: { open: true, metric } })}>
      ⓘ
    </button>
  );
}
