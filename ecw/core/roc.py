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
    n_pos = int((y == 1).sum())
    if n_pos == 0 or n_pos == len(y):
        raise ValueError("a curve needs both classes")


def _upper_counts(
    x: NDArray[np.float64], y: NDArray[np.int8]
) -> tuple[NDArray[np.float64], NDArray[np.int64], NDArray[np.int64]]:
    u, inverse = np.unique(x, return_inverse=True)
    pos = np.bincount(inverse, weights=(y == 1), minlength=len(u)).astype(np.int64)
    neg = np.bincount(inverse, weights=(y != 1), minlength=len(u)).astype(np.int64)
    # Strictest first: threshold +inf, then the midpoint below the largest value, ...
    tp = np.concatenate([[0], np.cumsum(pos[::-1])])
    fp = np.concatenate([[0], np.cumsum(neg[::-1])])
    thresholds = np.concatenate([[np.inf], _midpoints(u)[::-1], [-np.inf]])
    return thresholds, tp, fp


def confusion_curve(x: NDArray[np.float64], y: NDArray[np.int8], direction: Direction) -> Curve:
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y)
    _check(x, y)
    if direction == "upper":
        thresholds, tp, fp = _upper_counts(x, y)
    elif direction == "lower":
        neg_thresholds, tp, fp = _upper_counts(-x, y)
        thresholds = -neg_thresholds
    else:
        raise ValueError(f"unknown direction {direction!r}")
    P = int((y == 1).sum())
    return Curve(thresholds, tp, fp, P, len(y) - P, direction)
