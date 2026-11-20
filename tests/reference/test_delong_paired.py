"""M4-T03: paired DeLong test (REQ-9.1-02, R5 paired)."""

from __future__ import annotations

import numpy as np
import pytest

from ecw.core.ci import delong_paired
from tests.reference.delong_reference import paired


def correlated(seed: int, rho: float, n: int = 120) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    y = rng.integers(0, 2, n).astype(np.int8)
    y[:4] = [0, 1, 0, 1]
    a = rng.normal(size=n) + y
    b = rho * a + np.sqrt(1 - rho**2) * rng.normal(size=n) + 0.5 * y
    if seed % 2:
        a, b = np.round(a, 1), np.round(b, 1)  # ties
    return y, a, b


@pytest.mark.parametrize("block", range(10))
def test_r5_paired_vs_reference(block: int) -> None:
    """200 seeded cases in 10 blocks (one test per case is too slow)."""
    for seed in range(block * 20, (block + 1) * 20):
        _test_r5_paired_vs_reference_case(seed)


def _test_r5_paired_vs_reference_case(seed: int) -> None:
    rho = [0.0, 0.5, 0.95][seed % 3]
    y, a, b = correlated(seed, rho)
    ref_delta, ref_var = paired(a, b, y)
    r = delong_paired(y, a, b)
    assert abs(r.delta - ref_delta) <= 1e-12
    assert abs(r.se**2 - ref_var) <= 1e-6
    from scipy.stats import norm

    z = ref_delta / np.sqrt(ref_var)
    assert abs(r.z - z) <= 1e-6 * max(1, abs(z))
    assert abs(r.p - 2 * norm.sf(abs(z))) <= 1e-6


def test_identical_scores() -> None:
    y, a, _ = correlated(1, 0.0)
    r = delong_paired(y, a, a.copy())
    assert (r.delta, r.p) == (0.0, 1.0)


def test_swap_negates() -> None:
    y, a, b = correlated(2, 0.5)
    r1, r2 = delong_paired(y, a, b), delong_paired(y, b, a)
    assert r2.delta == pytest.approx(-r1.delta) and r2.z == pytest.approx(-r1.z)
    assert r2.p == pytest.approx(r1.p)


@pytest.mark.statistical
def test_null_rejection_rate() -> None:
    rejections = 0
    for seed in range(500):
        rng = np.random.default_rng(10_000 + seed)
        y = np.repeat([0, 1], 150).astype(np.int8)
        a = rng.normal(size=300) + y
        b = rng.normal(size=300) + y  # same d' = 1, independent
        rejections += delong_paired(y, a, b).p < 0.05
    assert 0.03 <= rejections / 500 <= 0.07
