"""M5-T04: k-fold cross-validation (REQ-7.1-06)."""

from __future__ import annotations

import numpy as np
import pytest

from ecw.core.split import SplitConfig, kfold, split

Y = (np.random.default_rng(0).random(600) < 0.3).astype(np.int8)
R = split(SplitConfig(seed=1), Y)


def test_folds_partition() -> None:
    folds = kfold(R, Y, 5, seed=1)
    pool = np.flatnonzero(R.assignment != 2)
    held = np.concatenate([h for _, h in folds])
    assert sorted(held.tolist()) == sorted(pool.tolist())
    for fit, hold in folds:
        assert not set(fit) & set(hold)
        assert not set(fit) & set(np.flatnonzero(R.assignment == 2))


def test_stratified_fold_counts() -> None:
    folds = kfold(R, Y, 5, seed=1)
    pool = R.assignment != 2
    for cls in (0, 1):
        size = int((pool & (Y == cls)).sum())
        for _, hold in folds:
            assert abs(int((Y[hold] == cls).sum()) - size / 5) <= 1


def test_grouped_folds() -> None:
    groups = np.repeat(np.arange(120), 5)
    folds = kfold(R, Y, 4, groups=groups, seed=1)
    for _, hold in folds:
        for g in np.unique(groups[hold]):
            assert set(np.flatnonzero(groups == g)) & set(np.flatnonzero(R.assignment != 2)) <= set(
                hold
            )


@pytest.mark.parametrize("k", [1, 10_000])
def test_invalid_k(k: int) -> None:
    with pytest.raises(ValueError, match="k"):
        kfold(R, Y, k, seed=1)


def test_seeded() -> None:
    a, b = kfold(R, Y, 5, seed=3), kfold(R, Y, 5, seed=3)
    assert all(np.array_equal(x[1], y[1]) for x, y in zip(a, b, strict=True))
