"""Threshold stability panel (spec §9.1 "Chosen threshold value", §9.2).

The active criterion is re-run on each bootstrap resample. The resulting thresholds
(always values of the original threshold grid) give a histogram, a 95% range, and the
TPR/FPR ranges those thresholds produce on the full data.

Verdict: unstable when the 95% range is wider than half the feature's standard
deviation (N38; the ratio is checked against D02 and D16 in the statistical suite).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

from ecw.core.band import band_front
from ecw.core.bootstrap import B_INTERACTIVE, resample_weights
from ecw.core.criteria import ConfusionPoints, CriterionSpec, choose
from ecw.core.roc import confusion_curve
from ecw.core.rules import BandMode

STABILITY_RATIO = 0.5
Form = Literal["upper", "lower", "inside", "outside"]


@dataclass(frozen=True)
class Stability:
    thresholds: NDArray[np.float64]  # one per resample (band: the edge with the wider range)
    histogram: dict[str, Any]
    threshold_range: tuple[float, float]
    tpr_range: tuple[float, float]
    fpr_range: tuple[float, float]
    verdict: str  # "stable" or "unstable"
    text: str
    edge_ranges: tuple[tuple[float, float], tuple[float, float]] | None = None


def _range(v: NDArray[np.float64]) -> tuple[float, float]:
    lo, hi = np.percentile(v, [2.5, 97.5])
    return float(lo), float(hi)


def _histogram(v: NDArray[np.float64], bins: int = 20) -> dict[str, Any]:
    finite = v[np.isfinite(v)]
    if finite.size == 0:
        return {"edges": [], "counts": [], "infinite": int(v.size)}
    lo, hi = float(finite.min()), float(finite.max())
    if lo == hi:
        lo, hi = lo - 0.5, hi + 0.5
    counts, edges = np.histogram(finite, bins=bins, range=(lo, hi))
    extra = int(v.size - finite.size)
    return {
        "edges": edges.tolist(),
        "counts": counts.tolist() + ([extra] if extra else []),
        "infinite": extra,
    }


def threshold_stability(
    x: NDArray[np.float64],
    y: NDArray[np.int8],
    form: Form,
    spec: CriterionSpec,
    *,
    B: int = B_INTERACTIVE,
    seed: int,
    groups: NDArray[np.int64] | None = None,
    scale: float | None = None,
) -> Stability:
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y)
    scale = float(np.std(x, ddof=1)) if scale is None else scale
    draws = resample_weights(y, groups=groups, B=B, seed=seed, purpose="stability")
    if form in ("upper", "lower"):
        full = confusion_curve(x, y, form)
        idx = []
        for w in draws:
            c = confusion_curve(x, y, form, weights=w)
            idx.append(choose(ConfusionPoints.from_curve(c), spec).index)
        k = np.asarray(idx)
        thresholds = full.thresholds[k]
        tprs, fprs = full.tpr[k], full.fpr[k]
        edge_ranges = None
        lo, hi = _range(thresholds)
        width = hi - lo
    else:
        mode: BandMode = "inside" if form == "inside" else "outside"
        a_s, b_s, tprs_l, fprs_l = [], [], [], []
        P, N = int((y == 1).sum()), int((y != 1).sum())
        for w in draws:
            front = band_front(x, y, mode, weights=w)
            i = choose(ConfusionPoints.from_band(front), spec).index
            a, b = front.a[i], front.b[i]
            inside = (x >= a) & (x <= b)
            called = inside if form == "inside" else ~inside
            a_s.append(a)
            b_s.append(b)
            tprs_l.append((called & (y == 1)).sum() / P)
            fprs_l.append((called & (y != 1)).sum() / N)
        av, bv = np.asarray(a_s), np.asarray(b_s)
        ra, rb = _range(av), _range(bv)
        edge_ranges = (ra, rb)
        wider = av if (ra[1] - ra[0]) >= (rb[1] - rb[0]) else bv
        thresholds = wider
        lo, hi = _range(wider)
        width = max(ra[1] - ra[0], rb[1] - rb[0])
        tprs, fprs = np.asarray(tprs_l), np.asarray(fprs_l)
    stable = bool(np.isfinite(width) and width <= STABILITY_RATIO * scale)
    if stable:
        text = f"Stable: 95% of resamples choose a threshold between {lo:.3g} and {hi:.3g}"
    else:
        text = (
            f"Unstable: thresholds range from {lo:.3g} to {hi:.3g}; "
            "collect more data or use a coarser criterion."
        )
    return Stability(
        thresholds=np.asarray(thresholds, dtype=np.float64),
        histogram=_histogram(np.asarray(thresholds, dtype=np.float64)),
        threshold_range=(lo, hi),
        tpr_range=_range(np.asarray(tprs, dtype=np.float64)),
        fpr_range=_range(np.asarray(fprs, dtype=np.float64)),
        verdict="stable" if stable else "unstable",
        text=text,
        edge_ranges=edge_ranges,
    )
