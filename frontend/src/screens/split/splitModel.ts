/** The split bar's model (spec §7.2): two dividers at cumulative percentages, 5% snapping,
 * every part keeps at least 5%, typed shares are kept exactly. */
export const SNAP = 5;
export const MIN_PART = 5;

export interface Shares {
  train: number;
  validation: number;
  test: number;
}

export const snap5 = (v: number) => Math.round(v / SNAP) * SNAP;

export function dividers(s: Shares): [number, number] {
  return [s.train, s.train + s.validation];
}

/** Move one divider to `pct` (0–100), snapped, without crossing the other or squeezing a
 * part below MIN_PART. */
export function moveDivider(s: Shares, which: 0 | 1, pct: number): Shares {
  const [a, b] = dividers(s);
  let v = snap5(pct);
  if (which === 0) {
    v = Math.min(Math.max(v, MIN_PART), b - MIN_PART);
    return { train: v, validation: b - v, test: 100 - b };
  }
  v = Math.min(Math.max(v, a + MIN_PART), 100 - MIN_PART);
  return { train: a, validation: v - a, test: 100 - v };
}

/** Typed shares: kept exactly when they are positive and add up to 100. */
export function fromTyped(train: number, validation: number, test: number): Shares | string {
  const parts = [train, validation, test];
  if (parts.some((p) => !Number.isFinite(p) || p <= 0)) return "Every part needs a positive share.";
  const sum = parts.reduce((x, y) => x + y, 0);
  if (Math.abs(sum - 100) > 1e-9) return `The three shares must add up to 100, not ${sum}.`;
  return { train, validation, test };
}
