"""Band rules: search over all (a, b) edge pairs (spec §5.1 "Band search").

Candidate edges are the midpoints between consecutive unique values plus ±inf (N10),
so a tied value is never split; with more than 2,000 unique values, the midpoints
nearest to 200 quantiles are used instead. Every pair a <= b gives one (FPR, TPR) point;
the band ROC is the upper Pareto front of those points.

- ``inside``: positive if a <= x <= b
- ``outside``: positive if x < a or x > b (the complement)
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from ecw.core.roc import _midpoints
from ecw.core.rules import BandMode

MAX_EXACT_UNIQUE = 2000
N_QUANTILE_EDGES = 200


def band_candidates(x: NDArray[np.float64]) -> NDArray[np.float64]:
    u = np.unique(x[np.isfinite(x)])
    mids = _midpoints(u)
    if len(u) > MAX_EXACT_UNIQUE:
        levels = (np.arange(N_QUANTILE_EDGES) + 0.5) / N_QUANTILE_EDGES
        q = np.quantile(x, levels)
        idx = np.clip(np.searchsorted(mids, q), 0, len(mids) - 1)
        left = np.clip(idx - 1, 0, len(mids) - 1)
        nearest = np.where(np.abs(mids[left] - q) <= np.abs(mids[idx] - q), left, idx)
        mids = np.unique(mids[nearest])
    return np.concatenate([[-np.inf], mids, [np.inf]])


@dataclass(frozen=True)
class BandFront:
    """Pareto-front band rules, strictest (fewest positives) first."""

    a: NDArray[np.float64]
    b: NDArray[np.float64]
    tp: NDArray[np.int64]
    fp: NDArray[np.int64]
    P: int
    N: int
    mode: BandMode

    def roc(self) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
        """(FPR, TPR) of the front closed with (0, 0) and (1, 1), for plotting and area.

        The endpoints are always achievable (an empty band; everything positive) but may
        be dominated, so they are not front points themselves.
        """
        fpr, tpr = self.fp / self.N, self.tp / self.P
        if fpr[0] > 0 or tpr[0] > 0:
            fpr, tpr = np.concatenate([[0.0], fpr]), np.concatenate([[0.0], tpr])
        if fpr[-1] < 1 or tpr[-1] < 1:
            fpr, tpr = np.concatenate([fpr, [1.0]]), np.concatenate([tpr, [1.0]])
        return fpr, tpr


def _pair_counts(
    x: NDArray[np.float64],
    flag: NDArray[np.bool_],
    edges: NDArray[np.float64],
    weights: NDArray[np.int64] | None = None,
) -> tuple[NDArray[np.int64], NDArray[np.int64]]:
    """Per edge: (weighted) number of flagged values < edge and <= edge."""
    order = np.argsort(x[flag], kind="stable")
    v = x[flag][order]
    w = np.ones(len(v), dtype=np.int64) if weights is None else weights[flag][order]
    cum = np.concatenate([[0], np.cumsum(w)])
    lt = cum[np.searchsorted(v, edges, side="left")]
    le = cum[np.searchsorted(v, edges, side="right")]
    return lt.astype(np.int64), le.astype(np.int64)


@dataclass(frozen=True)
class BandPrep:
    """Per-feature work shared by repeated band searches (bootstrap resamples)."""

    inverse: NDArray[np.int64]  # unique-value index of each row
    n_unique: int
    edges: NDArray[np.float64]
    lt: NDArray[np.int64]  # number of unique values < each edge
    le: NDArray[np.int64]  # number of unique values <= each edge
    i: NDArray[np.int64]
    j: NDArray[np.int64]


def prepare_band(x: NDArray[np.float64]) -> BandPrep:
    x = np.asarray(x, dtype=np.float64)
    u, inverse = np.unique(x, return_inverse=True)
    edges = band_candidates(x)
    i, j = np.triu_indices(len(edges))  # all pairs a = edges[i] <= b = edges[j]
    return BandPrep(
        inverse.astype(np.int64),
        len(u),
        edges,
        np.searchsorted(u, edges, side="left").astype(np.int64),
        np.searchsorted(u, edges, side="right").astype(np.int64),
        i.astype(np.int64),
        j.astype(np.int64),
    )


def _cum_counts(
    prep: BandPrep, flag: NDArray[np.bool_], w: NDArray[np.int64] | None
) -> tuple[NDArray[np.int64], NDArray[np.int64]]:
    weights = flag.astype(np.int64) if w is None else np.where(flag, w, 0)
    per_value = np.bincount(prep.inverse, weights=weights, minlength=prep.n_unique)
    cum = np.concatenate([[0], np.cumsum(per_value)]).astype(np.int64)
    return cum[prep.lt], cum[prep.le]


def band_front(
    x: NDArray[np.float64],
    y: NDArray[np.int8],
    mode: BandMode,
    weights: NDArray[np.int64] | None = None,
    prep: BandPrep | None = None,
) -> BandFront:
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y)
    if prep is None and np.isnan(x).any():
        raise ValueError("x contains missing values; drop them before a band search")
    pos, neg = y == 1, y != 1
    w = None if weights is None else np.asarray(weights, dtype=np.int64)
    P = int(pos.sum()) if w is None else int(w[pos].sum())
    N = int(neg.sum()) if w is None else int(w[neg].sum())
    if P == 0 or N == 0:
        raise ValueError("a band search needs both classes")
    prep = prep or prepare_band(x)
    edges, i, j = prep.edges, prep.i, prep.j
    lt_p, le_p = _cum_counts(prep, pos, w)
    lt_n, le_n = _cum_counts(prep, neg, w)
    tp = le_p[j] - lt_p[i]
    fp = le_n[j] - lt_n[i]
    if mode == "outside":
        tp, fp = P - tp, N - fp
    elif mode != "inside":
        raise ValueError(f"unknown band mode {mode!r}")
    width = j - i
    # Order: FPR ascending, TPR descending, then narrowest band, then leftmost.
    order = np.lexsort((i, width, -tp, fp))
    tp_o = tp[order]
    best = np.maximum.accumulate(tp_o)
    keep = np.ones(len(order), dtype=bool)
    keep[1:] = tp_o[1:] > best[:-1]  # strictly better TPR than anything at lower or equal FPR
    sel = order[keep]
    return BandFront(edges[i[sel]], edges[j[sel]], tp[sel], fp[sel], P, N, mode)
