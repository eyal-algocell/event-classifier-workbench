/**
 * Pure geometry for the draggable threshold (spec §5.4). The client only moves geometry;
 * every metric comes from the server for the chosen grid index (N44).
 */

/** Grid index for a dragged value, as ecw.core.criteria.snap: beyond the data the rule
 * calls nothing or everything; inside, the nearest finite grid threshold. */
export function snapIndex(thresholds: number[], value: number, xMin: number, xMax: number): number {
  if (!thresholds.length) return 0;
  let maxI = 0;
  let minI = 0;
  thresholds.forEach((t, i) => {
    if (t > (thresholds[maxI] ?? -Infinity)) maxI = i;
    if (t < (thresholds[minI] ?? Infinity)) minI = i;
  });
  if (value > xMax) return maxI;
  if (value < xMin) return minI;
  let best = -1;
  let dist = Infinity;
  thresholds.forEach((t, i) => {
    if (!Number.isFinite(t)) return;
    const d = Math.abs(t - value);
    if (d < dist) {
      dist = d;
      best = i;
    }
  });
  if (best >= 0) return best;
  return value >= xMax ? maxI : minI;
}

/** Move `k` grid steps in value order (positive k = towards larger values), clamped. */
export function stepIndex(thresholds: number[], index: number, k: number): number {
  const order = thresholds.map((t, i) => [t, i] as const).sort((a, b) => a[0] - b[0]);
  const pos = order.findIndex(([, i]) => i === index);
  if (pos < 0) return index;
  const next = Math.min(order.length - 1, Math.max(0, pos + k));
  return order[next]?.[1] ?? index;
}

/** Index of the largest (end = true) or smallest threshold value: Home / End keys. */
export function endIndex(thresholds: number[], end: boolean): number {
  let best = 0;
  thresholds.forEach((t, i) => {
    const b = thresholds[best] ?? 0;
    if (end ? t > b : t < b) best = i;
  });
  return best;
}

/** Band edges always satisfy a ≤ b, whichever line was dragged past the other. */
export function orderBand(a: number, b: number): [number, number] {
  return a <= b ? [a, b] : [b, a];
}

/** Data value under a pixel, for a linear x scale [d0, d1] ↦ [0, width]. */
export function pixelToValue(px: number, width: number, d0: number, d1: number): number {
  const f = Math.min(1, Math.max(0, px / Math.max(1, width)));
  return d0 + f * (d1 - d0);
}
