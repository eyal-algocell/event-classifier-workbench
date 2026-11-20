"""M3-T05: PR curve and average precision (R3, REQ-5.2-05, REQ-6.3-14)."""

from __future__ import annotations

import numpy as np
import pytest
from sklearn.metrics import average_precision_score, precision_recall_curve

from ecw.core.roc import average_precision, confusion_curve, pr_curve
from tests.helpers.datasets import SHIPPED, random_binary, shipped_arrays

NUMERIC = [d for d in SHIPPED if d != "D13"]


@pytest.mark.parametrize("dataset_id", NUMERIC)
def test_ap_vs_sklearn(dataset_id: str) -> None:
    feats, y, _ = shipped_arrays(dataset_id)
    for x in feats.values():
        keep = ~np.isnan(x)
        xs, ys = x[keep], y[keep]
        assert (
            abs(
                average_precision(confusion_curve(xs, ys, "upper"))
                - average_precision_score(ys, xs)
            )
            <= 1e-12
        )
        assert (
            abs(
                average_precision(confusion_curve(xs, ys, "lower"))
                - average_precision_score(ys, -xs)
            )
            <= 1e-12
        )


@pytest.mark.parametrize("block", range(10))
def test_pr_arrays_vs_sklearn(block: int) -> None:
    """500 seeded cases in 10 blocks (one test per case is too slow)."""
    for seed in range(block * 50, (block + 1) * 50):
        _test_pr_arrays_vs_sklearn_case(seed)


def _test_pr_arrays_vs_sklearn_case(seed: int) -> None:
    x, y = random_binary(
        int(np.random.default_rng(seed).integers(2, 200)), ties=seed % 2 == 0, seed=seed
    )
    pr = pr_curve(confusion_curve(x, y, "upper"))
    ref_p, ref_r, _ = precision_recall_curve(y, x)
    # sklearn: thresholds increasing, ending at (precision 1, recall 0); ours: strictest first.
    np.testing.assert_allclose(pr.precision, ref_p[::-1], rtol=0, atol=1e-12)
    np.testing.assert_allclose(pr.recall, ref_r[::-1], rtol=0, atol=1e-12)
    assert (
        abs(average_precision(confusion_curve(x, y, "upper")) - average_precision_score(y, x))
        <= 1e-12
    )


def test_constant_feature_ap_is_prevalence() -> None:
    y = np.array([1, 0, 0, 0, 1, 0, 0, 0, 0, 0], dtype=np.int8)
    assert abs(average_precision(confusion_curve(np.ones(10), y, "upper")) - 0.2) <= 1e-15
