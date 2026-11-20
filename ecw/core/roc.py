"""Single-feature ROC and PR computation (spec §5.1–5.2).

Thresholds sit at midpoints between consecutive unique values, so tied values are never
split, and the grid is closed with ±inf (nothing positive / everything positive).

A :class:`Curve` lists operating points from the strictest threshold (nothing called
positive, the ROC point (0, 0)) to the most permissive (everything positive, (1, 1)),
for either rule form:

- ``upper``: positive if x >= t (thresholds decreasing along the curve);
- ``lower``: positive if x <= t (thresholds increasing along the curve).

The lower form is computed as the upper form of -x, which also gives the right
adjacent-float convention for each direction (N11).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

Direction = Literal["upper", "lower"]


def _midpoints(u: NDArray[np.float64]) -> NDArray[np.float64]:
    """Midpoints of sorted unique values, overflow-free; adjacent floats take the upper value."""
    a, b = u[:-1], u[1:]
    mid = a / 2.0 + b / 2.0
    # If a and b are adjacent floats the midpoint rounds onto one of them; using b keeps
    # "x >= t" separating a (negative side) from b (positive side).
    return np.where((mid <= a) | (mid >= b), b, mid)


def threshold_grid(x: NDArray[np.float64]) -> NDArray[np.float64]:
    """Sorted thresholds: -inf, the midpoints between unique values, +inf."""
    u = np.unique(x)  # -0.0 and 0.0 are one value
    return np.concatenate([[-np.inf], _midpoints(u), [np.inf]])


@dataclass(frozen=True)
class Curve:
    thresholds: NDArray[np.float64]  # strictest first
    tp: NDArray[np.int64]
    fp: NDArray[np.int64]
    P: int
    N: int
    direction: Direction
    x_min: float = float("nan")  # data range, used to snap manual thresholds
    x_max: float = float("nan")

    @property
    def fn(self) -> NDArray[np.int64]:
        return self.P - self.tp

    @property
    def tn(self) -> NDArray[np.int64]:
        return self.N - self.fp

    @property
    def tpr(self) -> NDArray[np.float64]:
        return self.tp / self.P

    @property
    def fpr(self) -> NDArray[np.float64]:
        return self.fp / self.N


def _check(x: NDArray[np.float64], y: NDArray[np.int8]) -> None:
    if x.shape != y.shape or x.ndim != 1:
        raise ValueError("x and y must be 1-D arrays of the same length")
    if np.isnan(x).any():
        raise ValueError("x contains missing values; drop them before computing a curve")
    if not ((y == 1).any() and ((y != 1) & (y != -1)).any()):
        raise ValueError("a curve needs both classes")


def _upper_counts(
    x: NDArray[np.float64], y: NDArray[np.int8], w: NDArray[np.int64] | None = None
) -> tuple[NDArray[np.float64], NDArray[np.int64], NDArray[np.int64]]:
    u, inverse = np.unique(x, return_inverse=True)
    ones = np.ones(len(x), dtype=np.int64) if w is None else w
    pos = np.bincount(inverse, weights=ones * (y == 1), minlength=len(u)).astype(np.int64)
    neg = np.bincount(inverse, weights=ones * (y != 1), minlength=len(u)).astype(np.int64)
    # Strictest first: threshold +inf, then the midpoint below the largest value, ...
    tp = np.concatenate([[0], np.cumsum(pos[::-1])])
    fp = np.concatenate([[0], np.cumsum(neg[::-1])])
    thresholds = np.concatenate([[np.inf], _midpoints(u)[::-1], [-np.inf]])
    return thresholds, tp, fp


def confusion_curve(
    x: NDArray[np.float64],
    y: NDArray[np.int8],
    direction: Direction,
    weights: NDArray[np.int64] | None = None,
) -> Curve:
    """Confusion counts at every grid threshold.

    ``weights`` (non-negative integers, one per row) count each row that many times: a
    bootstrap resample without copying the data. The grid stays that of all of ``x``.
    """
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y)
    w = None if weights is None else np.asarray(weights, dtype=np.int64)
    _check(x, y if w is None else np.where(w > 0, y, -1))
    if direction == "upper":
        thresholds, tp, fp = _upper_counts(x, y, w)
    elif direction == "lower":
        neg_thresholds, tp, fp = _upper_counts(-x, y, w)
        thresholds = -neg_thresholds
    else:
        raise ValueError(f"unknown direction {direction!r}")
    return Curve(
        thresholds, tp, fp, int(tp[-1]), int(fp[-1]), direction, float(x.min()), float(x.max())
    )


def roc_points(curve: Curve) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """(FPR, TPR) from (0, 0) to (1, 1). Ties across classes give one diagonal step."""
    return curve.fpr, curve.tpr


def auc(curve: Curve) -> float:
    """Trapezoidal area under the ROC = Mann–Whitney U / (n₊·n₋) (spec §5.2)."""
    fpr, tpr = roc_points(curve)
    return float(np.sum(np.diff(fpr) * (tpr[1:] + tpr[:-1]) / 2.0))


@dataclass(frozen=True)
class PartialAuc:
    raw: float  # area under the ROC for FPR in [0, alpha]
    standardized: float  # McClish: 0.5 = chance, 1 = perfect
    alpha: float


def partial_auc(curve: Curve, alpha: float = 0.1) -> PartialAuc:
    """Partial AUC over FPR in [0, alpha], raw and McClish-standardized (spec §5.2)."""
    if not 0.0 < alpha <= 1.0:
        raise ValueError(f"alpha must be in (0, 1], got {alpha}")
    fpr, tpr = roc_points(curve)
    stop = int(np.searchsorted(fpr, alpha, side="right"))
    x = np.concatenate([fpr[:stop], [alpha]])
    # TPR at FPR = alpha by linear interpolation between the bracketing points.
    y_end = float(np.interp(alpha, fpr, tpr)) if alpha < 1.0 else float(tpr[-1])
    y = np.concatenate([tpr[:stop], [y_end]])
    raw = float(np.sum(np.diff(x) * (y[1:] + y[:-1]) / 2.0))
    lo, hi = alpha * alpha / 2.0, alpha
    standardized = 0.5 * (1.0 + (raw - lo) / (hi - lo)) if alpha < 1.0 else raw
    return PartialAuc(raw, standardized, alpha)


@dataclass(frozen=True)
class PRCurve:
    recall: NDArray[np.float64]  # strictest first, starting at recall 0
    precision: NDArray[np.float64]


def pr_curve(curve: Curve) -> PRCurve:
    """Precision–recall points, strictest first: (recall 0, precision 1), then every
    operating point (the layout of scikit-learn's ``precision_recall_curve``)."""
    called = curve.tp[1:] + curve.fp[1:]
    precision = curve.tp[1:] / called
    recall = curve.tp[1:] / curve.P
    return PRCurve(np.concatenate([[0.0], recall]), np.concatenate([[1.0], precision]))


def average_precision(curve: Curve) -> float:
    """Step-wise AP = Σ (Rₙ − Rₙ₋₁)·Pₙ over operating points (spec §5.2; not interpolated)."""
    called = curve.tp + curve.fp
    with np.errstate(invalid="ignore", divide="ignore"):
        precision = np.where(called > 0, curve.tp / np.maximum(called, 1), 0.0)
    recall = curve.tp / curve.P
    return float(np.sum(np.diff(recall) * precision[1:]))
