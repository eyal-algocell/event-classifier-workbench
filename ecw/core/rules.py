"""Single-feature decision rules and their exact text (spec §5.1, §5.2, §10.3).

A missing value is never positive: any comparison with a missing value is false (N35).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from ecw.core.format import format_threshold
from ecw.core.roc import Direction

BandMode = Literal["inside", "outside"]


def _neighbours(x: NDArray[np.float64], t: float) -> tuple[float, float]:
    """The unique data values just below and just above the threshold."""
    u = np.unique(x[np.isfinite(x)])
    below, above = u[u < t], u[u >= t]
    return (
        float(below[-1]) if below.size else math.nan,
        float(above[0]) if above.size else math.nan,
    )


@dataclass(frozen=True)
class ThresholdRule:
    direction: Direction
    threshold: float
    low: float = math.nan  # neighbouring unique values, used only to print the threshold
    high: float = math.nan

    @classmethod
    def from_data(
        cls, direction: Direction, threshold: float, x: NDArray[np.float64]
    ) -> ThresholdRule:
        lo, hi = _neighbours(np.asarray(x, dtype=np.float64), threshold)
        if direction == "lower":
            # x <= t: the value equal to t (adjacent-float case) belongs to the positive side.
            u = np.unique(x[np.isfinite(x)])
            below, above = u[u <= threshold], u[u > threshold]
            lo = float(below[-1]) if below.size else math.nan
            hi = float(above[0]) if above.size else math.nan
        return cls(direction, threshold, lo, hi)

    def predict(self, x: NDArray[np.float64]) -> NDArray[np.bool_]:
        x = np.asarray(x, dtype=np.float64)
        with np.errstate(invalid="ignore"):
            out = x >= self.threshold if self.direction == "upper" else x <= self.threshold
        return np.asarray(out & ~np.isnan(x))

    def text(self, feature: str) -> str:
        t = self.threshold
        if math.isinf(t):
            never = (t > 0) == (self.direction == "upper")
            return "never true" if never else "always true"
        op = "≥" if self.direction == "upper" else "≤"
        return f"{feature} {op} {_edge_text(t, self.low, self.high)}"


def _edge_text(t: float, low: float, high: float) -> str:
    """Threshold text. A threshold equal to a data value (the adjacent-float case) can only
    separate that value from its neighbour if printed exactly, so it prints in full."""
    if t == low or t == high:
        return repr(float(t) + 0.0)
    return format_threshold(t, low, high)


@dataclass(frozen=True)
class BandRule:
    mode: BandMode
    a: float
    b: float
    a_low: float = math.nan  # neighbouring unique values of each edge, for printing
    a_high: float = math.nan
    b_low: float = math.nan
    b_high: float = math.nan

    @classmethod
    def from_data(cls, mode: BandMode, a: float, b: float, x: NDArray[np.float64]) -> BandRule:
        xs = np.asarray(x, dtype=np.float64)
        al, ah = _neighbours(xs, a)
        bl, bh = _neighbours(xs, b)
        return cls(mode, a, b, al, ah, bl, bh)

    def __post_init__(self) -> None:
        if self.a > self.b:
            raise ValueError("band edges must satisfy a <= b")

    def predict(self, x: NDArray[np.float64]) -> NDArray[np.bool_]:
        x = np.asarray(x, dtype=np.float64)
        with np.errstate(invalid="ignore"):
            inside = (x >= self.a) & (x <= self.b)
            out = inside if self.mode == "inside" else (x < self.a) | (x > self.b)
        return np.asarray(out & ~np.isnan(x))

    def text(self, feature: str) -> str:
        a = _edge_text(self.a, self.a_low, self.a_high)
        b = _edge_text(self.b, self.b_low, self.b_high)
        lo_open, hi_open = math.isinf(self.a), math.isinf(self.b)
        if self.mode == "inside":
            if lo_open and hi_open:
                return "always true"
            if lo_open:
                return f"{feature} ≤ {b}"
            if hi_open:
                return f"{feature} ≥ {a}"
            return f"{a} ≤ {feature} ≤ {b}"
        if lo_open and hi_open:
            return "never true"
        if lo_open:
            return f"{feature} > {b}"
        if hi_open:
            return f"{feature} < {a}"
        return f"{feature} < {a} or {feature} > {b}"
