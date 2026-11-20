"""M3-T03: AUC vs scikit-learn and Mann-Whitney (R1, R4, REQ-5.2-03)."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.stats import mannwhitneyu
from sklearn.metrics import roc_auc_score

from ecw.core.roc import auc, confusion_curve
from ecw.synth import generate
from tests.helpers.datasets import SHIPPED, random_binary, shipped_arrays

NUMERIC = [d for d in SHIPPED if d != "D13"]


def _auc(x: np.ndarray, y: np.ndarray) -> float:
    return auc(confusion_curve(x, y, "upper"))


@pytest.mark.parametrize("dataset_id", NUMERIC)
def test_auc_vs_sklearn(dataset_id: str) -> None:
    feats, y, _ = shipped_arrays(dataset_id)
    for x in feats.values():
        keep = ~np.isnan(x)
        assert abs(_auc(x[keep], y[keep]) - roc_auc_score(y[keep], x[keep])) <= 1e-12


def test_auc_vs_sklearn_d18() -> None:
    ds = generate("D18")
    y = ds.frame["label"].to_numpy(dtype=np.int8)
    for col in ds.frame.columns[:-1]:
        x = ds.frame[col].to_numpy()
        keep = ~np.isnan(x)
        assert abs(_auc(x[keep], y[keep]) - roc_auc_score(y[keep], x[keep])) <= 1e-12


@pytest.mark.parametrize("block", range(10))
def test_auc_random(block: int) -> None:
    """1000 seeded cases in 10 blocks (one test per case is too slow)."""
    for seed in range(block * 100, (block + 1) * 100):
        _test_auc_random_case(seed)


def _test_auc_random_case(seed: int) -> None:
    x, y = random_binary(
        int(np.random.default_rng(seed).integers(2, 300)), ties=seed % 2 == 1, seed=seed
    )
    assert abs(_auc(x, y) - roc_auc_score(y, x)) <= 1e-12


@pytest.mark.parametrize("block", range(10))
def test_auc_vs_mannwhitneyu(block: int) -> None:
    """200 seeded cases in 10 blocks (one test per case is too slow)."""
    for seed in range(block * 20, (block + 1) * 20):
        _test_auc_vs_mannwhitneyu_case(seed)


def _test_auc_vs_mannwhitneyu_case(seed: int) -> None:
    x, y = random_binary(150, ties=seed % 2 == 0, seed=seed)
    pos, neg = x[y == 1], x[y == 0]
    u = mannwhitneyu(pos, neg, alternative="two-sided").statistic
    assert abs(_auc(x, y) - u / (len(pos) * len(neg))) <= 1e-12


def test_all_tied_is_one_half() -> None:
    assert _auc(np.ones(8), np.array([0, 1] * 4, dtype=np.int8)) == 0.5
