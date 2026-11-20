"""M5-T03: grouped split (REQ-7.1-03, P13)."""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from ecw.core.split import GroupColumnRequired, SplitConfig, SplitMode, split

CFG = SplitConfig(mode=SplitMode.GROUPED, seed=1)


@given(st.integers(6, 80), st.integers(0, 2**31))
def test_p13_no_group_in_two_parts(n_groups: int, seed: int) -> None:
    rng = np.random.default_rng(seed)
    sizes = rng.integers(1, 30, n_groups)
    groups = np.repeat(np.arange(n_groups), sizes)
    y = (rng.random(len(groups)) < 0.4).astype(np.int8)
    r = split(SplitConfig(mode=SplitMode.GROUPED, seed=seed), y, groups=groups)
    for g in range(n_groups):
        assert len(np.unique(r.assignment[groups == g])) == 1


def test_requires_group_column() -> None:
    with pytest.raises(GroupColumnRequired):
        split(CFG, np.array([0, 1] * 10, dtype=np.int8))


def test_row_shares_close_to_target() -> None:
    groups = np.repeat(np.arange(60), 20)
    y = (np.random.default_rng(0).random(1200) < 0.5).astype(np.int8)
    r = split(CFG, y, groups=groups)
    shares = [float((r.assignment == p).mean()) * 100 for p in range(3)]
    assert all(abs(s - t) <= 5 for s, t in zip(shares, (60, 20, 20), strict=True))


def test_group_level_stratification() -> None:
    rng = np.random.default_rng(3)
    groups = np.repeat(np.arange(100), 10)
    group_prev = np.where(np.arange(100) < 30, 0.9, 0.1)
    y = (rng.random(1000) < group_prev[groups]).astype(np.int8)
    r = split(SplitConfig(mode=SplitMode.GROUPED, seed=2), y, groups=groups)
    overall = y.mean()
    for p in range(3):
        prev = y[r.assignment == p].mean()
        assert abs(prev - overall) / overall <= 0.30
