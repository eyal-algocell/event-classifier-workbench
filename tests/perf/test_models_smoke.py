"""M6-T24: rule search and tree latency (REQ-15-04 early check)."""

from __future__ import annotations

import time

import numpy as np
import pytest

from ecw.core.criteria import CriterionSpec
from ecw.core.models.tree import fit_tree_rules
from ecw.core.rulesearch import search_pairs
from tests.unit.models.helpers import xy

pytestmark = pytest.mark.perf


def test_rule_search_all_pairs() -> None:
    X, y, names = xy("D17", n=10_000)
    ticks: list[float] = []
    t0 = time.perf_counter()
    res = search_pairs(
        X,
        y,
        None,
        None,
        names,
        CriterionSpec("youden"),
        progress=lambda f: ticks.append(time.perf_counter()),
    )
    elapsed = time.perf_counter() - t0
    assert res.pairs_evaluated == 780 and elapsed <= 30.0
    gaps = np.diff([t0, *ticks])
    assert gaps.max() <= 1.0  # progress at least every second


def test_depth4_tree() -> None:
    X, y, names = xy("D17", n=10_000)
    t0 = time.perf_counter()
    fit_tree_rules(X, y, names, depth=4, seed=0)
    assert time.perf_counter() - t0 <= 1.0
