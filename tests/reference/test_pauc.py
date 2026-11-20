"""M3-T04: partial AUC (REQ-5.2-04, REQ-6.3-13)."""

from __future__ import annotations

import numpy as np
import pytest
from sklearn.metrics import roc_auc_score

from ecw.core.roc import auc, confusion_curve, partial_auc
from tests.helpers.datasets import SHIPPED, random_binary, shipped_arrays

NUMERIC = [d for d in SHIPPED if d != "D13"]


def mcclish_raw(std: float, alpha: float) -> float:
    lo, hi = alpha**2 / 2, alpha
    return (2 * std - 1) * (hi - lo) + lo


@pytest.mark.parametrize("alpha", [0.01, 0.1, 0.5])
@pytest.mark.parametrize("dataset_id", NUMERIC)
def test_standardized_vs_sklearn(dataset_id: str, alpha: float) -> None:
    feats, y, _ = shipped_arrays(dataset_id)
    for x in feats.values():
        keep = ~np.isnan(x)
        p = partial_auc(confusion_curve(x[keep], y[keep], "upper"), alpha)
        assert abs(p.standardized - roc_auc_score(y[keep], x[keep], max_fpr=alpha)) <= 1e-12
        assert abs(p.raw - mcclish_raw(p.standardized, alpha)) <= 1e-12


@pytest.mark.parametrize("block", range(10))
def test_standardized_random(block: int) -> None:
    """300 seeded cases in 10 blocks (one test per case is too slow)."""
    for seed in range(block * 30, (block + 1) * 30):
        _test_standardized_random_case(seed)


def _test_standardized_random_case(seed: int) -> None:
    x, y = random_binary(120, ties=seed % 2 == 0, seed=seed)
    p = partial_auc(confusion_curve(x, y, "upper"), 0.1)
    assert abs(p.standardized - roc_auc_score(y, x, max_fpr=0.1)) <= 1e-12


def test_alpha_one_is_auc() -> None:
    x, y = random_binary(200, ties=False, seed=1)
    c = confusion_curve(x, y, "upper")
    assert abs(partial_auc(c, 1.0).raw - auc(c)) <= 1e-12


def test_chance_and_perfect() -> None:
    chance = confusion_curve(np.ones(10), np.array([0, 1] * 5, dtype=np.int8), "upper")
    p = partial_auc(chance, 0.1)
    assert abs(p.raw - 0.005) <= 1e-15 and abs(p.standardized - 0.5) <= 1e-12
    perfect = confusion_curve(np.arange(10.0), np.array([0] * 5 + [1] * 5, dtype=np.int8), "upper")
    p = partial_auc(perfect, 0.1)
    assert abs(p.raw - 0.1) <= 1e-15 and abs(p.standardized - 1.0) <= 1e-12


def test_default_alpha_and_bounds() -> None:
    x, y = random_binary(50, ties=False, seed=2)
    c = confusion_curve(x, y, "upper")
    assert partial_auc(c).alpha == 0.1
    for bad in (0.0, -0.1, 1.5):
        with pytest.raises(ValueError, match="alpha"):
            partial_auc(c, bad)
