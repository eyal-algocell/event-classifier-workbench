"""M4-T01: DeLong variance (REQ-9.1-01, R5)."""

from __future__ import annotations

import numpy as np
import pytest

from ecw.core.ci import delong
from tests.helpers.datasets import random_binary
from tests.reference.delong_reference import auc_and_variance


@pytest.mark.parametrize("block", range(10))
def test_r5_variance_vs_reference(block: int) -> None:
    """200 seeded cases in 10 blocks (one test per case is too slow)."""
    for seed in range(block * 20, (block + 1) * 20):
        _test_r5_variance_vs_reference_case(seed)


def _test_r5_variance_vs_reference_case(seed: int) -> None:
    rng = np.random.default_rng(seed)
    n = int(rng.integers(4, 150))
    x, y = random_binary(n, ties=seed % 3 == 0, seed=seed)
    if seed % 5 == 0:  # unbalanced classes
        y = (rng.random(n) < 0.1).astype(np.int8)
        y[:2] = [0, 1]
    if y.sum() < 2 or (y == 0).sum() < 2:
        y[:4] = [0, 1, 0, 1]
    ref_auc, ref_var = auc_and_variance(x, y)
    r = delong(x, y)
    assert abs(r.auc - ref_auc) <= 1e-12
    assert abs(r.variance - ref_var) <= 1e-6
    assert abs(r.variance - ref_var) <= 1e-12  # actual agreement is far tighter than R5


def test_hand_worked_case() -> None:
    x = np.array([3.0, 4.0, 1.0, 3.5])
    y = np.array([1, 1, 0, 0], dtype=np.int8)
    r = delong(x, y)
    assert r.auc == 0.75
    assert r.v10.tolist() == [0.5, 1.0] and r.v01.tolist() == [1.0, 0.5]
    assert r.variance == pytest.approx(0.125, abs=1e-15)


def test_perfect_separation_has_zero_variance() -> None:
    r = delong(np.arange(10.0), np.array([0] * 5 + [1] * 5, dtype=np.int8))
    assert r.auc == 1.0 and r.variance == 0.0


def test_single_member_class() -> None:
    r = delong(np.array([1.0, 2.0, 3.0]), np.array([0, 0, 1], dtype=np.int8))
    assert np.isnan(r.variance) and r.small_counts


def test_lower_direction_uses_negated_scores() -> None:
    x, y = random_binary(80, ties=True, seed=3)
    assert delong(x, y, "lower").auc == pytest.approx(1 - delong(x, y).auc, abs=1e-12)
    assert delong(x, y, "lower").variance == pytest.approx(delong(x, y).variance, abs=1e-12)
