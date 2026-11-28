import { useEffect, useState } from "react";
import type { ThresholdResult } from "../api/types";
import { go } from "../app/actions";
import { EmptyState, ErrorState, InlineProgress } from "../app/states";
import { store, useStore } from "../state/store";
import { useApi } from "../state/useApi";
import { CriterionPicker } from "./single/CriterionPicker";
import { loadThreshold, useRanking, useRoc, useUncertainty, type Uncertainty } from "./single/data";
import { DistributionPanel } from "./single/DistributionPanel";
import { ConfusionMatrix, MetricCards } from "./single/MetricCards";
import { RankingTable } from "./single/RankingTable";
import { PrPanel, RocPanel } from "./single/RocPanel";
import { StabilityPanel } from "./single/StabilityPanel";
import { WhatItMeans } from "../drawer/warnings";

export function SingleFeature() {
  const session = useStore((s) => s.session);
  const mode = useStore((s) => s.mode);
  const feature = useStore((s) => s.feature);
  const threshold = useStore((s) => s.threshold);
  const form = useStore((s) => s.form);
  const ranking = useRanking(mode === "expert");
  const roc = useRoc(feature);
  const committedRevision = session?.revision;
  // intervals at the operating point (committed band or threshold); the stability panel
  // below is shown for the threshold form only
  const unc = useUncertainty(feature, committedRevision);
  const [refined, setRefined] = useState<Uncertainty | null>(null);
  const [crit, setCrit] = useState<{ criterion: string; params: Record<string, number> } | null>(null);

  // default feature: the best-ranked usable one
  useEffect(() => {
    if (!feature && ranking.data) {
      const first = ranking.data.rows.find((r) => !r.excluded);
      if (first) store.set({ feature: first.feature });
    }
  }, [feature, ranking.data]);

  // the feature's committed (or default) threshold
  const epoch = useStore((s) => s.epoch);
  useEffect(() => {
    if (feature && form === "threshold") void loadThreshold(feature).catch(() => undefined);
  }, [feature, form, epoch]);

  // the criterion optimum, shown as a separate marker once the threshold is moved by hand
  const lastCrit = crit ?? (threshold && threshold.criterion !== "manual" && threshold.criterion !== "band"
    ? { criterion: threshold.criterion, params: threshold.params as Record<string, number> } : null);
  const optimal = useApi<ThresholdResult>(
    "optimal",
    feature && threshold?.criterion === "manual"
      ? () => store.api.post("/api/threshold", { feature, criterion: lastCrit?.criterion ?? "youden", params: lastCrit?.params ?? {} })
      : null,
    [feature, threshold?.criterion, lastCrit?.criterion, JSON.stringify(lastCrit?.params ?? {})],
  );

  if (!session) {
    return <EmptyState title="No dataset yet" text="Load a dataset to rank its features and choose a threshold."
      action={{ label: "Load a file", onClick: () => go("load") }} />;
  }
  if (ranking.error) return <ErrorState error={ranking.error} onRetry={ranking.reload} />;
  if (!ranking.data) return <InlineProgress label="Ranking the features" />;
  // a refined (B = 2,000) result holds only for the operating point it was computed at
  // kept across a commit's refresh (the ROC band holds), never across features
  const base = unc.data && unc.data.feature === feature ? unc.data : null;
  const uncertainty = refined && refined.feature === feature && base && !unc.refreshing && refined.point === base.point
    ? refined : base;
  const promoted = Boolean(roc.data?.pr_promoted);
  const t = threshold && threshold.feature === feature ? threshold : null;
  return (
    <section className="stack" data-testid="screen-single" aria-labelledby="single-title">
      <h1 id="single-title">Single feature{feature ? `: ${feature}` : ""}</h1>
      <RankingTable ranking={ranking.data} refreshing={ranking.refreshing} onOpen={(f) => {
        // the open feature again: nothing changes, and nothing would reload a cleared result
        if (f === feature) return;
        setRefined(null);
        setCrit(null);
        store.set({ feature: f, threshold: null });
      }} />
      {feature && <CriterionPicker key={feature} feature={feature} current={t} band={form === "band"}
        onApplied={(criterion, params) => setCrit({ criterion, params })} />}
      {roc.error && <ErrorState error={roc.error} onRetry={roc.reload} />}
      {feature && roc.data && (
        <>
          {promoted && (
            <p className="note" data-testid="imbalance-note" data-tour-id="imbalance-note">
              True events are rare here, so the precision–recall curve leads: it shows how many alarms are real,
              which the ROC curve hides when false events vastly outnumber true ones.
            </p>
          )}
          <div className="chart-grid" data-testid="single-grid">
            <DistributionPanel roc={roc.data} />
            {promoted ? (
              <>
                <PrPanel roc={roc.data} threshold={t} main />
                <RocPanel roc={roc.data} threshold={t} optimal={optimal.data} uncertainty={uncertainty ?? null} main={false} />
              </>
            ) : (
              <>
                <RocPanel roc={roc.data} threshold={t} optimal={optimal.data} uncertainty={uncertainty ?? null} main />
                <PrPanel roc={roc.data} threshold={t} main={false} />
              </>
            )}
          </div>
          {t && (
            <WhatItMeans id="single">
              <p>{t.sentence}</p>
              <p>
                Moving the line to the right calls fewer events true: fewer false alarms, but more true events missed.
                The ROC curve shows every possible line at once; the dot is the one you chose.
              </p>
            </WhatItMeans>
          )}
          {t && (
            <div className="chart-grid">
              <ConfusionMatrix t={t} />
              <MetricCards t={t} boot={uncertainty && t.point !== undefined && uncertainty.point === t.point
                ? uncertainty.fixed : null} />
              {form === "threshold" && (
                <StabilityPanel feature={feature} base={uncertainty ?? null} refreshing={unc.refreshing} onRefined={setRefined} paucAlpha={roc.data.pauc.alpha} />
              )}
            </div>
          )}
        </>
      )}
    </section>
  );
}
