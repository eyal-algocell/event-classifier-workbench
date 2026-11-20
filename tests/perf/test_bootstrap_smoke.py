"""M4-T13: bootstrap latency at 10,000 rows (REQ-15-05 early check)."""

from __future__ import annotations

import threading
import time

import numpy as np
import pytest

from ecw.core.bootstrap import Cancelled, curve_cis, roc_band
from ecw.core.criteria import CriterionSpec
from ecw.core.stability import threshold_stability

pytestmark = pytest.mark.perf
RNG = np.random.default_rng(0)
Y = RNG.integers(0, 2, 10_000).astype(np.int8)
X = RNG.normal(size=10_000) + Y


def full_panel(B: int) -> None:
    curve_cis(X, Y, "upper", B=B, seed=1, alpha=0.1, target_fpr=0.05)
    threshold_stability(X, Y, "upper", CriterionSpec("youden"), B=B, seed=1)
    roc_band(X, Y, "upper", B=B, seed=1)


def test_bootstrap_budgets() -> None:
    t = time.perf_counter()
    full_panel(200)
    assert time.perf_counter() - t <= 2.0
    t = time.perf_counter()
    full_panel(2000)
    assert time.perf_counter() - t <= 20.0


def test_cancel_is_prompt() -> None:
    ev = threading.Event()
    stopped: list[float] = []

    def run() -> None:
        try:
            curve_cis(X, Y, "upper", B=2000, seed=1, cancel=ev)
        except Cancelled:
            stopped.append(time.perf_counter())

    th = threading.Thread(target=run)
    th.start()
    time.sleep(0.3)
    t0 = time.perf_counter()
    ev.set()
    th.join(timeout=5)
    assert stopped and stopped[0] - t0 <= 0.2
