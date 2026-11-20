"""M3-T23: early latency check for ranking and curves (REQ-15-02, REQ-15-01 server half)."""

from __future__ import annotations

import time

import numpy as np
import pytest

from ecw.core.criteria import CRITERIA, ConfusionPoints, CriterionSpec, choose
from ecw.core.dataset import HandlingChoices, prepare
from ecw.core.io import RawTable, SourceInfo
from ecw.core.mapping import infer_mapping
from ecw.core.ranking import rank_features
from ecw.core.roc import confusion_curve
from ecw.synth import generate

pytestmark = pytest.mark.perf

PARAMS = {
    "target_fpr": {"alpha": 0.01},
    "target_tpr": {"beta": 0.9},
    "target_precision": {"p": 0.5},
    "max_fbeta": {"beta": 1.0},
    "min_cost": {"c_fp": 1.0, "c_fn": 5.0},
    "manual": {"index": 1},
}


def best_of(fn, n: int = 5) -> float:  # type: ignore[no-untyped-def]
    times = []
    for _ in range(n):
        t = time.perf_counter()
        fn()
        times.append(time.perf_counter() - t)
    return min(times)


def test_ranking_40_features_10k_rows() -> None:
    frame = generate("D17", n=10_000).frame.astype(str).replace("nan", "")
    table = RawTable(tuple(frame.columns), frame, np.arange(2, 10_002), SourceInfo("x", "0", 0))
    ds = prepare(table, infer_mapping(table), HandlingChoices())
    assert best_of(lambda: rank_features(ds)) <= 1.0


def test_curve_and_all_criteria_100k_rows() -> None:
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 100_000).astype(np.int8)
    x = rng.normal(size=100_000) + y

    def run() -> None:
        p = ConfusionPoints.from_curve(confusion_curve(x, y, "upper"))
        for name in CRITERIA:
            choose(p, CriterionSpec(name, PARAMS.get(name, {})))

    assert best_of(run) <= 0.3
