"""M4-T02: AUC confidence interval (REQ-9.1-01, REQ-9-01)."""

from __future__ import annotations

import numpy as np

from ecw.core.ci import Z95, delong
from tests.helpers.datasets import random_binary


def test_wald_interval_clipped() -> None:
    for seed in range(50):
        x, y = random_binary(60, ties=seed % 2 == 0, seed=seed)
        r = delong(x, y)
        lo, hi = r.ci()
        assert lo == max(0.0, r.auc - Z95 * r.se) and hi == min(1.0, r.auc + Z95 * r.se)
        assert lo <= r.auc <= hi


def test_ci_at_perfect_separation() -> None:
    r = delong(np.arange(10.0), np.array([0] * 5 + [1] * 5, dtype=np.int8))
    assert r.ci() == (1.0, 1.0)
