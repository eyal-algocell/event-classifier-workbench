import { ErrorState, InlineProgress } from "../app/states";
import { store, useStore } from "../state/store";
import { useApi } from "../state/useApi";

interface Explanation {
  key: string;
  name: string;
  aliases: string[] | null;
  meaning: string;
  formula: string | null;
  when_it_matters: string | null;
  pitfall: string | null;
  your_data: { formula: string; sentence: string } | null;
}

/** The six fields of spec §6.1, in order, with live counts from the current matrix. */
export function ExplanationPanel({ metric }: { metric: string }) {
  const counts = useStore((s) => s.threshold?.confusion.counts ?? null);
  const mode = useStore((s) => s.mode);
  const q = counts ? { tp: counts.tp, fp: counts.fp, fn: counts.fn, tn: counts.tn, mode } : { mode };
  const e = useApi<Explanation>("explain", () => store.api.get(`/api/explain/${metric}`, q),
    [metric, counts?.tp, counts?.fp, counts?.fn, counts?.tn, mode]);
  if (e.error) return <ErrorState error={e.error} onRetry={e.reload} />;
  if (!e.data) return <InlineProgress label="Loading the explanation" />;
  const x = e.data;
  return (
    <article className="stack explanation" data-testid="explanation" data-metric-key={metric}>
      <h3 data-testid="explain-name">
        {x.name}{x.aliases?.length ? <span className="muted"> ({x.aliases.join(", ")})</span> : null}
      </h3>
      <section><h4>Meaning</h4><p data-testid="explain-meaning">{x.meaning}</p></section>
      <section><h4>Formula</h4><p data-testid="explain-formula"><code>{x.formula ?? "—"}</code></p></section>
      <section>
        <h4>Your data now</h4>
        <div data-testid="explain-yourdata">
          {x.your_data ? (
            <>
              <p><code data-testid="explain-yourdata-formula">{x.your_data.formula}</code></p>
              <p data-testid="explain-yourdata-sentence">{x.your_data.sentence}</p>
            </>
          ) : <p className="muted">Choose a threshold to see this with your counts.</p>}
        </div>
      </section>
      <section><h4>When it matters</h4><p data-testid="explain-when">{x.when_it_matters ?? "—"}</p></section>
      <section><h4>Pitfall</h4><p data-testid="explain-pitfall">{x.pitfall || "—"}</p></section>
    </article>
  );
}
