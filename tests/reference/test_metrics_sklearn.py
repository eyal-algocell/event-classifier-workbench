"""M3-T06: metrics vs scikit-learn and SciPy (REQ-6.3-07..10, REQ-6.3-15)."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.stats import ks_2samp
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    f1_score,
    fbeta_score,
    matthews_corrcoef,
)

from ecw.core.metrics import compute, ks
from ecw.core.roc import confusion_curve
from tests.helpers.datasets import random_binary


@pytest.mark.parametrize("block", range(10))
def test_vs_sklearn(block: int) -> None:
    """200 seeded cases in 10 blocks (one test per case is too slow)."""
    for seed in range(block * 20, (block + 1) * 20):
        _test_vs_sklearn_case(seed)


def _test_vs_sklearn_case(seed: int) -> None:
    rng = np.random.default_rng(seed)
    y = rng.integers(0, 2, 80)
    p = rng.integers(0, 2, 80)
    y[:2], p[:2] = [0, 1], [1, 0]  # all four cells can occur; margins non-zero
    y[2:4], p[2:4] = [1, 0], [1, 0]
    tp = int(((p == 1) & (y == 1)).sum())
    fp = int(((p == 1) & (y == 0)).sum())
    fn = int(((p == 0) & (y == 1)).sum())
    tn = int(((p == 0) & (y == 0)).sum())
    m = compute(tp, fp, fn, tn, beta=2.0)
    assert abs(m["accuracy"] - accuracy_score(y, p)) <= 1e-12
    assert abs(m["balanced_accuracy"] - balanced_accuracy_score(y, p)) <= 1e-12
    assert abs(m["f1"] - f1_score(y, p)) <= 1e-12
    assert abs(m["fbeta"] - fbeta_score(y, p, beta=2.0)) <= 1e-12
    assert abs(m["mcc"] - matthews_corrcoef(y, p)) <= 1e-12


@pytest.mark.parametrize("block", range(10))
def test_ks_vs_scipy(block: int) -> None:
    """200 seeded cases in 10 blocks (one test per case is too slow)."""
    for seed in range(block * 20, (block + 1) * 20):
        _test_ks_vs_scipy_case(seed)


def _test_ks_vs_scipy_case(seed: int) -> None:
    x, y = random_binary(150, ties=seed % 2 == 0, seed=seed)
    expected = ks_2samp(x[y == 1], x[y == 0]).statistic
    assert abs(ks(confusion_curve(x, y, "upper")) - expected) <= 1e-12
