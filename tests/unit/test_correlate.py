"""M2 review: fast pairwise correlations for V12 and the profile heatmap."""

from __future__ import annotations

import numpy as np
import pytest
from scipy import stats

from ecw.core.correlate import pairwise_pearson, pairwise_spearman

RNG = np.random.default_rng(4)


def data(n: int = 400, k: int = 5, missing: float = 0.0) -> np.ndarray:
    base = RNG.normal(size=(n, 1))
    x = base + RNG.normal(size=(n, k)) * np.linspace(0.2, 3, k)
    x[:, -1] = np.exp(x[:, -1])  # a monotone, non-linear column
    if missing:
        x[RNG.random(x.shape) < missing] = np.nan
    return x


def test_pearson_pairwise_complete_is_exact() -> None:
    x = data(missing=0.1)
    r = pairwise_pearson(x)
    for i in range(x.shape[1]):
        for j in range(x.shape[1]):
            keep = ~np.isnan(x[:, i]) & ~np.isnan(x[:, j])
            expected = 1.0 if i == j else stats.pearsonr(x[keep, i], x[keep, j]).statistic
            assert abs(r[i, j] - expected) <= 1e-10, (i, j)


def test_spearman_exact_without_missing() -> None:
    x = data()
    r = pairwise_spearman(x)
    expected = stats.spearmanr(x).statistic
    np.testing.assert_allclose(r, expected, atol=1e-12)


def test_spearman_with_missing_is_close_to_pairwise_exact() -> None:
    # Ranks are taken per column once (not re-ranked per pair); with 5% missing values the
    # difference from exact pairwise-complete Spearman stays small.
    x = data(n=2000, missing=0.05)
    r = pairwise_spearman(x)
    for i in range(x.shape[1]):
        for j in range(i + 1, x.shape[1]):
            keep = ~np.isnan(x[:, i]) & ~np.isnan(x[:, j])
            exact = stats.spearmanr(x[keep, i], x[keep, j]).statistic
            assert abs(r[i, j] - exact) <= 0.01, (i, j)


def test_extreme_magnitudes_do_not_overflow() -> None:
    x = data(missing=0.05) * 1e300
    with np.errstate(over="raise", invalid="raise"):
        r = pairwise_pearson(x)
    assert np.isfinite(r).all()


def test_constant_column_and_short_overlap_are_nan() -> None:
    x = np.column_stack(
        [np.ones(50), RNG.normal(size=50), np.r_[RNG.normal(size=2), [np.nan] * 48]]
    )
    r = pairwise_pearson(x)
    assert np.isnan(r[0, 1]) and np.isnan(r[1, 2]) and r[1, 1] == 1.0
    assert r[0, 0] == 1.0  # the diagonal is 1 by definition


@pytest.mark.parametrize("fn", [pairwise_pearson, pairwise_spearman])
def test_symmetric(fn) -> None:  # type: ignore[no-untyped-def]
    r = fn(data(missing=0.1))
    np.testing.assert_allclose(r, r.T, atol=0, equal_nan=True)
