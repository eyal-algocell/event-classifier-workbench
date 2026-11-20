"""Threshold stability panel (spec §9.1 "Chosen threshold value", §9.2).

The active criterion is re-run on each bootstrap resample. The resulting thresholds
(always values of the original threshold grid) give a histogram, a 95% range, and the
TPR/FPR ranges those thresholds produce on the full data.

Verdict: unstable when the 95% range is wider than half the feature's standard
deviation (N38; the ratio is checked against D02 and D16 in the statistical suite).
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

from ecw.core.band import band_front, prepare_band
from ecw.core.bootstrap import B_INTERACTIVE, Cancelled, resample_weights
from ecw.core.criteria import ConfusionPoints, CriterionSpec, choose
from ecw.core.format import format_threshold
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
    n_failed: int = 0  # resamples where the criterion could not be applied (e.g. a lost class)


def _range(v: NDArray[np.float64]) -> tuple[float, float]:
    if v.size == 0:
        return float("nan"), float("nan")
    lo, hi = np.percentile(v, [2.5, 97.5], method="nearest")  # an actual resample value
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
    cancel: threading.Event | None = None,
    progress: Callable[[float], None] | None = None,
) -> Stability:
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y)
    scale = float(np.std(x, ddof=1)) if scale is None else scale
    raw_draws = resample_weights(y, groups=groups, B=B, seed=seed, purpose="stability")
    failed = 0

    def draws() -> Iterator[NDArray[np.int64]]:
        for b, w in enumerate(raw_draws):
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            yield w
            if progress is not None and ((b + 1) % 50 == 0 or b + 1 == B):
                progress((b + 1) / B)

    if form in ("upper", "lower"):
        full = confusion_curve(x, y, form)
        idx = []
        for w in draws():
            try:
                c = confusion_curve(x, y, form, weights=w)
            except ValueError:
                failed += 1
                continue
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
        prep = prepare_band(x)
        for w in draws():
            try:
                front = band_front(x, y, mode, weights=w, prep=prep)
            except ValueError:
                failed += 1
                continue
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
        text = (
            f"Stable: 95% of resamples choose a threshold between "
            f"{_edge_words(lo, form)} and {_edge_words(hi, form)}"
        )
    else:
        text = (
            f"Unstable: thresholds range from {_edge_words(lo, form)} to "
            f"{_edge_words(hi, form)}; "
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
        n_failed=failed,
    )


def _edge_words(t: float, form: str) -> str:
    """A threshold for the verdict text; infinite ones read as what the rule then does."""
    if np.isnan(t):
        return "undefined"
    if np.isinf(t):
        nothing = (t > 0) == (form != "lower")
        return "'never true'" if nothing else "'always true'"
    return format_threshold(float(t))
