"""M4-T04: Wilson intervals (REQ-9.1-03, R6)."""

from __future__ import annotations

import numpy as np
import pytest
from statsmodels.stats.proportion import proportion_confint

from ecw.core.ci import metric_cis, wilson


def test_r6_vs_statsmodels_small() -> None:
    for n in range(1, 61):
        for k in range(n + 1):
            lo, hi = wilson(k, n)
            ref = proportion_confint(k, n, method="wilson")
            assert abs(float(lo) - ref[0]) <= 1e-10 and abs(float(hi) - ref[1]) <= 1e-10, (k, n)


@pytest.mark.parametrize("block", range(10))
def test_r6_vs_statsmodels(block: int) -> None:
    """200 seeded cases in 10 blocks (one test per case is too slow)."""
    for seed in range(block * 20, (block + 1) * 20):
        _test_r6_vs_statsmodels_case(seed)


def _test_r6_vs_statsmodels_case(seed: int) -> None:
    rng = np.random.default_rng(seed)
    n = int(rng.integers(1, 1_000_000))
    k = int(rng.integers(0, n + 1))
    lo, hi = wilson(k, n)
    ref = proportion_confint(k, n, method="wilson")
    assert abs(float(lo) - ref[0]) <= 1e-10 and abs(float(hi) - ref[1]) <= 1e-10


def test_zero_n_is_nan_and_vectorized() -> None:
    lo, hi = wilson(np.array([0, 3, 0]), np.array([0, 10, 5]))
    assert np.isnan(lo[0]) and np.isnan(hi[0]) and lo[2] == 0.0 and lo.shape == (3,)


def test_metric_cis_use_the_right_counts() -> None:
    cis = metric_cis(91, 23, 9, 977)
    pairs = {
        "tpr": (91, 100),
        "fnr": (9, 100),
        "fpr": (23, 1000),
        "tnr": (977, 1000),
        "precision": (91, 114),
        "npv": (977, 986),
        "accuracy": (1068, 1100),
    }
    for key, (k, n) in pairs.items():
        ref = proportion_confint(k, n, method="wilson")
        assert cis[key] == pytest.approx(ref, abs=1e-12), key
