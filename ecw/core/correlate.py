"""Pairwise correlations over many columns with missing values (V12, profile heatmap).

Pearson is exact on pairwise-complete rows, computed for all pairs at once with masked
matrix products instead of one pass per pair.

Spearman ranks each column once (average ranks over its own present values) and takes
the masked Pearson of the ranks. Without missing values this is exactly Spearman's rho;
with missing values it differs slightly from re-ranking each pair's complete rows, which
would cost a full sort per pair (about an hour at 100k rows x 500 columns). V12 is a
screen at |rho| > 0.95 and the heatmap is descriptive, so the approximation is recorded
in DECISIONS.md rather than paid for.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray
from scipy.stats import rankdata

MIN_PERIODS = 3


def pairwise_pearson(x: NDArray[np.float64]) -> NDArray[np.float64]:
    """k x k Pearson correlations, each on the rows where both columns are present."""
    x = np.asarray(x, dtype=np.float64)
    present = ~np.isnan(x)
    m = present.astype(np.float64)
    # Scale and centre each column on its own present values: keeps every product finite
    # (values near 1e300 would otherwise overflow) and the sums well conditioned.
    scale = np.where(present, np.abs(x), 0.0).max(axis=0)
    scale[scale == 0] = 1.0
    z = np.where(present, x / scale, 0.0)
    counts = m.sum(axis=0)
    centre = np.divide(z.sum(axis=0), counts, out=np.zeros_like(counts), where=counts > 0)
    z = np.where(present, z - centre, 0.0)
    n = m.T @ m
    sx = z.T @ m  # [i, j]: sum of column i over rows where j is present
    sy = sx.T
    sxy = z.T @ z
    sxx = (z * z).T @ m
    syy = sxx.T
    with np.errstate(divide="ignore", invalid="ignore"):
        cov = sxy - sx * sy / n
        vx = sxx - sx * sx / n
        vy = syy - sy * sy / n
        r = cov / np.sqrt(vx * vy)
    # Near-zero variance after centring means a constant column on those rows.
    tiny = 1e-12 * np.maximum(n, 1.0)
    r = np.where((n >= MIN_PERIODS) & (vx > tiny) & (vy > tiny), np.clip(r, -1.0, 1.0), np.nan)
    np.fill_diagonal(r, 1.0)
    return np.asarray(r, dtype=np.float64)


def pairwise_spearman(x: NDArray[np.float64]) -> NDArray[np.float64]:
    """k x k Spearman correlations from per-column ranks (see module docstring)."""
    x = np.asarray(x, dtype=np.float64)
    ranks = np.full_like(x, np.nan)
    for j in range(x.shape[1]):
        col = x[:, j]
        ok = ~np.isnan(col)
        if ok.any():
            ranks[ok, j] = rankdata(col[ok])
    return pairwise_pearson(ranks)
