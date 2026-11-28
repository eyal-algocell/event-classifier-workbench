import type { Ranking, RocResult, ThresholdResult } from "../../api/types";
import { store, type Store } from "../../state/store";
import { useApi } from "../../state/useApi";
import type { Distribution } from "../Profile";

export interface Boot {
  estimate: number | null;
  ci: [number | null, number | null];
  widened: boolean;
  n_failed: number;
}

export interface Uncertainty {
  feature: string;
  part: string;
  B: number;
  /** The threshold the "fixed" intervals were computed at. */
  threshold: number | string | null;
  /** The operating point (committed band, else threshold) of the "fixed" intervals. */
  point: string;
  fixed: Record<string, Boot>;
  curve: Record<string, Boot>;
  roc_band: { grid: number[]; lower: number[]; upper: number[]; empirical: number[]; n_failed: number };
  stability: {
    histogram: { edges: number[]; counts: number[]; infinite: number };
    threshold_range: [number | string | null, number | string | null];
    tpr_range: [number | null, number | null];
    fpr_range: [number | null, number | null];
    verdict: "stable" | "unstable";
    text: string;
    n_failed: number;
  };
}

export const useRanking = (expert: boolean) =>
  // the rows do not depend on expert mode (only the pairwise detail does): keep them on screen
  useApi<Ranking>("ranking", () => store.api.get("/api/ranking", expert ? { pairwise: 5 } : undefined), [expert],
    { keepAcrossDeps: true });

export const useRoc = (feature: string | null) =>
  useApi<RocResult>("roc", feature ? () => store.api.post("/api/roc", { feature }) : null, [feature]);

export const useDistribution = (feature: string | null) =>
  useApi<Distribution & { part: string }>(
    "part-distribution", feature ? () => store.api.post("/api/distribution", { feature }) : null, [feature]);

/** B = 200 uncertainty for the feature's committed threshold (re-fetched after commits). */
export const useUncertainty = (feature: string | null, revision: number | undefined) =>
  useApi<Uncertainty>(
    "uncertainty", feature ? () => store.api.post("/api/uncertainty", { target: { feature } }) : null, [feature, revision],
    // ROC band and curve intervals do not depend on the threshold: keep them while the
    // commit's refresh runs. Threshold-bound parts are checked against it by the caller.
    { keepAcrossDeps: true });

/** The feature's operating point (committed band, else committed or default threshold) into the shared store. */
export async function loadThreshold(feature: string, s: Store = store): Promise<void> {
  // the operating point: a committed band (which opens the band form) or the threshold
  const t = await s.latest("threshold", () => s.api.get<ThresholdResult>("/api/operating-point", { feature }));
  if (t?.form === "band") {
    s.set({ form: "band", threshold: { ...t, index: -1, criterion: "band" } });
    return;
  }
  // the band form may have been chosen meanwhile: its result is the one on screen
  if (t && s.get().form === "threshold") {
    s.set({ threshold: t, thresholdRequest: { feature, criterion: t.criterion, params: t.params } });
  }
}
