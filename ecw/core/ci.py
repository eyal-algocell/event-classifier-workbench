"""Closed-form confidence intervals (spec §9.1).

- AUC: DeLong variance, computed with the midrank algorithm (Sun & Xu, 2014), O(n log n).
- ΔAUC between two scores on the same events: paired DeLong test.
- Proportions (TPR, FPR, precision, ...): Wilson score interval.

Bootstrap intervals live in ``ecw.core.bootstrap``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.stats import norm, rankdata

from ecw.core.roc import Direction

Z95 = float(norm.ppf(0.975))


@dataclass(frozen=True)
class DeLong:
    auc: float
    variance: float  # NaN when a class has fewer than two members
    v10: NDArray[np.float64]  # structural components of the positives
    v01: NDArray[np.float64]  # structural components of the negatives
    small_counts: bool

    @property
    def se(self) -> float:
        return math.sqrt(self.variance) if self.variance >= 0 else math.nan

    def ci(self, z: float = Z95) -> tuple[float, float]:
        """Wald interval AUC ± z·SE, clipped to [0, 1] (N18)."""
        if math.isnan(self.variance):
            return (math.nan, math.nan)
        half = z * self.se
        return (max(0.0, self.auc - half), min(1.0, self.auc + half))


def _components(
    scores: NDArray[np.float64], y: NDArray[np.int8]
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    pos, neg = scores[y == 1], scores[y != 1]
    m, n = len(pos), len(neg)
    tz = rankdata(np.concatenate([pos, neg]))  # midranks across both classes
    tx, ty = rankdata(pos), rankdata(neg)
    v10 = (tz[:m] - tx) / n
    v01 = 1.0 - (tz[m:] - ty) / m
    return v10, v01


def delong(x: NDArray[np.float64], y: NDArray[np.int8], direction: Direction = "upper") -> DeLong:
    scores = np.asarray(x, dtype=np.float64)
    if direction == "lower":
        scores = -scores
    y = np.asarray(y)
    v10, v01 = _components(scores, y)
    m, n = len(v10), len(v01)
    if m < 1 or n < 1:
        raise ValueError("DeLong needs both classes")
    auc = float(v10.mean())
    small = m < 2 or n < 2
    var = math.nan if small else float(np.var(v10, ddof=1) / m + np.var(v01, ddof=1) / n)
    return DeLong(auc, var, v10, v01, small)


@dataclass(frozen=True)
class PairedDeLong:
    delta: float  # AUC(score 1) − AUC(score 2)
    se: float
    z: float
    p: float  # two-sided
    ci: tuple[float, float]


def delong_paired(
    y: NDArray[np.int8], s1: NDArray[np.float64], s2: NDArray[np.float64]
) -> PairedDeLong:
    """Paired DeLong test for two scores on the same events (both oriented 'higher = positive')."""
    y = np.asarray(y)
    a10, a01 = _components(np.asarray(s1, dtype=np.float64), y)
    b10, b01 = _components(np.asarray(s2, dtype=np.float64), y)
    m, n = len(a10), len(a01)
    if m < 2 or n < 2:
        return PairedDeLong(
            float(a10.mean() - b10.mean()), math.nan, math.nan, math.nan, (math.nan, math.nan)
        )
    s10 = np.cov(np.vstack([a10, b10]), ddof=1)
    s01 = np.cov(np.vstack([a01, b01]), ddof=1)
    s = s10 / m + s01 / n
    delta = float(a10.mean() - b10.mean())
    var = max(float(s[0, 0] + s[1, 1] - 2.0 * s[0, 1]), 0.0)
    se = math.sqrt(var)
    if se == 0.0:
        z, p = (0.0, 1.0) if delta == 0.0 else (math.copysign(math.inf, delta), 0.0)
    else:
        z = delta / se
        p = float(2.0 * norm.sf(abs(z)))
    return PairedDeLong(delta, se, z, p, (delta - Z95 * se, delta + Z95 * se))


def wilson(
    k: NDArray[np.float64] | float, n: NDArray[np.float64] | float, z: float = Z95
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Wilson score interval for k successes out of n; NaN where n = 0."""
    k = np.asarray(k, dtype=np.float64)
    n = np.asarray(n, dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        p = k / n
        denom = 1.0 + z * z / n
        centre = (p + z * z / (2.0 * n)) / denom
        half = z * np.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / denom
        lo = np.where(n > 0, centre - half, np.nan)
        hi = np.where(n > 0, centre + half, np.nan)
    return np.clip(lo, 0.0, 1.0), np.clip(hi, 0.0, 1.0)


def metric_cis(tp: float, fp: float, fn: float, tn: float) -> dict[str, tuple[float, float]]:
    """Wilson intervals for the proportion metrics at a fixed threshold (spec §9.1)."""
    pairs = {
        "tpr": (tp, tp + fn),
        "fnr": (fn, tp + fn),
        "fpr": (fp, fp + tn),
        "tnr": (tn, fp + tn),
        "precision": (tp, tp + fp),
        "npv": (tn, tn + fn),
        "accuracy": (tp + tn, tp + fp + fn + tn),
    }
    out: dict[str, tuple[float, float]] = {}
    for key, (k, n) in pairs.items():
        lo, hi = wilson(k, n)
        out[key] = (float(lo), float(hi))
    return out
