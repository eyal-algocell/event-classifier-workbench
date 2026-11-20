"""M3-T02: ROC points vs scikit-learn (R2, REQ-5.2-02, E6)."""

from __future__ import annotations

import numpy as np
import pytest
from sklearn.metrics import roc_curve

from ecw.core.roc import confusion_curve, roc_points
from tests.helpers.datasets import SHIPPED, random_binary, shipped_arrays

NUMERIC = [d for d in SHIPPED if d != "D13"]  # D13 cells are text; it has its own tests


def _check(x: np.ndarray, y: np.ndarray) -> None:
    keep = ~np.isnan(x)
    x, y = x[keep], y[keep]
    fpr, tpr = roc_points(confusion_curve(x, y, "upper"))
    ref_fpr, ref_tpr, _ = roc_curve(y, x, drop_intermediate=False)
    np.testing.assert_allclose(fpr, ref_fpr, rtol=0, atol=1e-12)
    np.testing.assert_allclose(tpr, ref_tpr, rtol=0, atol=1e-12)
    lfpr, ltpr = roc_points(confusion_curve(x, y, "lower"))
    ref_fpr, ref_tpr, _ = roc_curve(y, -x, drop_intermediate=False)
    np.testing.assert_allclose(lfpr, ref_fpr, rtol=0, atol=1e-12)
    np.testing.assert_allclose(ltpr, ref_tpr, rtol=0, atol=1e-12)


@pytest.mark.parametrize("dataset_id", NUMERIC)
def test_roc_points_vs_sklearn(dataset_id: str) -> None:
    feats, y, _ = shipped_arrays(dataset_id)
    for x in feats.values():
        _check(x, y)


@pytest.mark.parametrize("block", range(10))
def test_roc_points_random(block: int) -> None:
    """1000 seeded cases in 10 blocks (one test per case is too slow)."""
    for seed in range(block * 100, (block + 1) * 100):
        _test_roc_points_random_case(seed)


def _test_roc_points_random_case(seed: int) -> None:
    x, y = random_binary(
        int(np.random.default_rng(seed).integers(2, 300)), ties=seed % 2 == 0, seed=seed
    )
    _check(x, y)


def test_tie_across_classes_is_one_diagonal_step() -> None:
    x = np.array([1.0, 2.0, 2.0, 3.0])
    y = np.array([0, 0, 1, 1], dtype=np.int8)
    fpr, tpr = roc_points(confusion_curve(x, y, "upper"))
    assert list(zip(fpr, tpr, strict=True)) == [(0, 0), (0, 0.5), (0.5, 1.0), (1.0, 1.0)]


def test_e6_all_tied() -> None:
    x = np.full(10, 4.2)
    y = np.array([0, 1] * 5, dtype=np.int8)
    fpr, tpr = roc_points(confusion_curve(x, y, "upper"))
    assert fpr.tolist() == [0.0, 1.0] and tpr.tolist() == [0.0, 1.0]
