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
        if self.direction == "lower" and not math.isnan(self.low) and t == self.low:
            return f"{feature} {op} {format_threshold(t, math.nan, self.high)}"
        return f"{feature} {op} {format_threshold(t, self.low, self.high)}"


@dataclass(frozen=True)
class BandRule:
    mode: BandMode
    a: float
    b: float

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
        a, b = format_threshold(self.a), format_threshold(self.b)
        if self.mode == "inside":
            return f"{a} ≤ {feature} ≤ {b}"
        return f"{feature} < {a} or {feature} > {b}"
