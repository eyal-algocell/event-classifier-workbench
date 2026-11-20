"""M5-T02: stratified and random splits (REQ-7.1-01, 02, P11, P12)."""

from __future__ import annotations

import numpy as np
from hypothesis import given
from hypothesis import strategies as st

from ecw.core.split import SplitConfig, SplitMode, split

proportions = (
    st.tuples(st.integers(1, 18), st.integers(1, 18))
    .map(lambda ab: (ab[0] * 5, ab[1] * 5, 100 - ab[0] * 5 - ab[1] * 5))
    .filter(lambda p: p[2] > 0)
)


@given(st.integers(10, 2000), st.floats(0.02, 0.98), proportions, st.integers(0, 2**31))
def test_p12_stratified_counts(n: int, prev: float, parts: tuple[int, int, int], seed: int) -> None:
    rng = np.random.default_rng(seed)
    y = (rng.random(n) < prev).astype(np.int8)
    r = split(SplitConfig(train=parts[0], validation=parts[1], test=parts[2], seed=seed), y)
    for cls in (0, 1):
        size = int((y == cls).sum())
        for part, share in enumerate(parts):
            count = int(((r.assignment == part) & (y == cls)).sum())
            assert abs(count - share / 100 * size) <= 1
    assert len(r.assignment) == n and set(np.unique(r.assignment)) <= {0, 1, 2}


def test_p11_seed() -> None:
    y = (np.arange(500) % 4 == 0).astype(np.int8)
    a = split(SplitConfig(seed=7), y).assignment
    b = split(SplitConfig(seed=7), y).assignment
    c = split(SplitConfig(seed=8), y).assignment
    assert np.array_equal(a, b) and not np.array_equal(a, c)


@given(st.integers(10, 1000), proportions, st.integers(0, 2**31))
def test_random_sizes(n: int, parts: tuple[int, int, int], seed: int) -> None:
    y = (np.random.default_rng(seed).random(n) < 0.3).astype(np.int8)
    cfg = SplitConfig(
        mode=SplitMode.RANDOM, train=parts[0], validation=parts[1], test=parts[2], seed=seed
    )
    r = split(cfg, y)
    for part, share in enumerate(parts):
        assert abs(int((r.assignment == part).sum()) - share / 100 * n) <= 1
