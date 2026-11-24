import { useState } from "react";
import { go } from "../app/actions";
import { EmptyState, ErrorState, InlineProgress } from "../app/states";
import { store, useStore } from "../state/store";
import { useApi } from "../state/useApi";
import { ErrorTable, Slices, TwoFeatureView } from "./combine/analysis";
import { ComparisonPanel, ModelExport, RoundingPanel, TestGate, type Comparison } from "./combine/evaluate";
import { FeatureSelector, L1Path, MAX_FEATURES, ModelForm, ModelList, type ModelSummary } from "./combine/setup";
import { useRanking } from "./single/data";
import { WhatItMeans } from "../drawer/warnings";

export function Combine() {
  const session = useStore((s) => s.session);
  const mode = useStore((s) => s.mode);
  const feature = useStore((s) => s.feature);
  const ranking = useRanking(false);
  const hasSplit = session?.split_version !== null && session?.split_version !== undefined;
  const models = useApi<{ models: ModelSummary[]; comparison: Comparison | null }>(
    "models", hasSplit ? () => store.api.get("/api/models") : null, [session?.split_version]);
  const [chosen, setSelected] = useState<string[] | null>(null);
  // until the user picks, the two best single features
  const selected = chosen ?? (ranking.data?.rows ?? [])
    .filter((r) => !r.excluded && r.auc_corrected !== null).slice(0, 2).map((r) => r.feature);

  if (!session) {
    return <EmptyState title="No dataset yet" text="Load a dataset first." action={{ label: "Load a file", onClick: () => go("load") }} />;
  }
  if (!hasSplit) {
    return (
      <EmptyState testId="combine-needs-split" title="Confirm a split first"
        text="Models are fitted on Train, tuned and compared on Validation, and tested once on Test, so they need a confirmed split."
        action={{ label: "Go to Split", onClick: () => go("split"), testId: "goto-split" }} />
    );
  }
  if (ranking.error) return <ErrorState error={ranking.error} onRetry={ranking.reload} />;
  if (!ranking.data) return <InlineProgress label="Ranking the features" />;
  const list = models.data?.models ?? [];
  const linear = [...list].reverse().find((m) => m.formula);
  const candidates = ranking.data.rows.filter((r) => !r.excluded && r.auc_corrected !== null).map((r) => r.feature);
  return (
    <section className="stack" data-testid="screen-combine" aria-labelledby="combine-title">
      <h1 id="combine-title">Combine features</h1>
      <WhatItMeans id="combine">
        <p>
          A model combines a few features into one score. It is worth it only if it catches clearly more true events
          than the best single feature at the same false-alarm rate: the verdict line says whether it does.
        </p>
      </WhatItMeans>
      <div className="chart-grid">
        <FeatureSelector ranking={ranking.data.rows} selected={selected} onChange={setSelected} />
        <ModelForm features={selected} />
        {mode === "expert" && <L1Path candidates={candidates} onUse={(f) => setSelected(f.slice(0, MAX_FEATURES))} />}
      </div>
      {models.error && <ErrorState error={models.error} onRetry={models.reload} />}
      <ModelList models={list} />
      {models.data?.comparison && <ComparisonPanel comparison={models.data.comparison} />}
      {linear && (
        <div className="chart-grid">
          <RoundingPanel model={linear} />
        </div>
      )}
      {list.length > 0 && list.map((m) => <ModelExport key={m.id} model={m} />)}
      {list.length > 0 && <TwoFeatureView key={`tf-${list.length}`} models={list} />}
      {(list.length > 0 || feature) && (
        <ErrorTable key={`err-${list.length}`} targets={[
          ...list.map((m) => ({ id: `model:${m.id}`, label: `${m.id} (${m.family})` })),
          ...(feature ? [{ id: `feature:${feature}`, label: `Single feature: ${feature}` }] : []),
        ]} />
      )}
      {(list.length > 0 || feature) && (
        <Slices key={`sl-${list.length}`} features={candidates} targets={[
          ...list.map((m) => ({ id: `model:${m.id}`, label: `${m.id} (${m.family})` })),
          ...(feature ? [{ id: `feature:${feature}`, label: `Single feature: ${feature}` }] : []),
        ]} />
      )}
      <TestGate key={list.length} models={list} feature={feature} />
    </section>
  );
}
