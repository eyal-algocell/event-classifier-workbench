"""Bootstrap confidence intervals (spec §9.1).

Resamples are integer weight vectors: weight k means "this row drawn k times". Every
statistic then runs on the original, once-sorted data (``confusion_curve(...,
weights=w)``), with no copying.

- Stratified (default): within each class, rows are drawn with replacement, so every
  resample keeps the class counts.
- Grouped (when a group column is mapped): whole groups are drawn with replacement, so
  correlated events stay together (N02).

Intervals are percentile intervals. If the percentile interval does not contain the
full-data estimate (possible for biased statistics or tiny samples), it is widened to
include it and flagged (N31), which makes P14 hold by construction.

All draws come from ``rng_for(seed, "bootstrap", purpose)``; the first B draws of a
longer run equal a shorter run with the same seed (B = 200 is a prefix of B = 2,000).
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from ecw.core.rng import rng_for

B_INTERACTIVE = 200
B_REFINED = 2000


class Cancelled(Exception):
    """The user cancelled a long bootstrap."""


@dataclass(frozen=True)
class BootResult:
    estimate: float
    samples: NDArray[np.float64]
    ci: tuple[float, float]
    widened: bool
    n_failed: int = 0  # resamples whose statistic was undefined (NaN)


def resample_weights(
    y: NDArray[np.int8],
    *,
    groups: NDArray[np.int64] | None = None,
    B: int,
    seed: int,
    purpose: str = "default",
) -> Iterator[NDArray[np.int64]]:
    """Yield B weight vectors (one count per row)."""
    rng = rng_for(seed, "bootstrap", purpose)
    n = len(y)
    if groups is None:
        classes = [np.flatnonzero(y == c) for c in (0, 1)]
        for _ in range(B):
            w = np.zeros(n, dtype=np.int64)
            for idx in classes:
                if idx.size:
                    w += np.bincount(idx[rng.integers(0, idx.size, idx.size)], minlength=n)
            yield w
    else:
        uniq, member = np.unique(groups, return_inverse=True)
        for _ in range(B):
            draws = np.bincount(rng.integers(0, len(uniq), len(uniq)), minlength=len(uniq))
            yield draws[member].astype(np.int64)


def percentile_ci(
    samples: NDArray[np.float64], estimate: float, level: float = 0.95
) -> tuple[tuple[float, float], bool]:
    ok = samples[~np.isnan(samples)]
    if ok.size == 0:
        return (np.nan, np.nan), False
    tail = (1.0 - level) / 2.0 * 100.0
    lo, hi = (float(v) for v in np.percentile(ok, [tail, 100.0 - tail]))
    widened = False
    if not np.isnan(estimate) and not lo <= estimate <= hi:
        lo, hi, widened = min(lo, estimate), max(hi, estimate), True
    return (lo, hi), widened


def bootstrap(
    stat: Callable[[NDArray[np.int64]], float],
    y: NDArray[np.int8],
    *,
    B: int = B_INTERACTIVE,
    seed: int,
    groups: NDArray[np.int64] | None = None,
    purpose: str = "default",
    cancel: threading.Event | None = None,
    progress: Callable[[float], None] | None = None,
    batch: int = 50,
) -> BootResult:
    estimate = float(stat(np.ones(len(y), dtype=np.int64)))
    samples = np.empty(B, dtype=np.float64)
    for b, w in enumerate(resample_weights(y, groups=groups, B=B, seed=seed, purpose=purpose)):
        if cancel is not None and b % batch == 0 and cancel.is_set():
            raise Cancelled()
        try:
            samples[b] = stat(w)
        except ValueError:  # e.g. a grouped resample that lost a class
            samples[b] = np.nan
        if progress is not None and ((b + 1) % batch == 0 or b + 1 == B):
            progress((b + 1) / B)
    ci, widened = percentile_ci(samples, estimate)
    return BootResult(estimate, samples, ci, widened, int(np.isnan(samples).sum()))
