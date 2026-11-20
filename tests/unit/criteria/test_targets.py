"""M3-T14: target FPR / TPR and unmet constraints (REQ-5.3-03, 04, 13, E13)."""

from __future__ import annotations

import numpy as np

from ecw.core.criteria import ConfusionPoints, CriterionSpec, choose
from ecw.core.roc import confusion_curve


def pts(x: np.ndarray, y: np.ndarray) -> tuple[ConfusionPoints, object]:
    c = confusion_curve(x, y, "upper")
    return ConfusionPoints.from_curve(c), c


def test_target_tpr() -> None:
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 200).astype(np.int8)
    x = rng.normal(size=200) + y
    p, _ = pts(x, y)
    ch = choose(p, CriterionSpec("target_tpr", {"beta": 0.8}))
    assert p.tpr[ch.index] >= 0.8 and ch.feasible
    better = (p.tpr >= 0.8) & (p.fpr < p.fpr[ch.index])
    assert not better.any()


def test_e13_unreachable_fpr() -> None:
    # 50 negatives: the smallest non-zero FPR is 0.02. The highest scores are negatives,
    # so no threshold catches a true event at FPR <= 0.1%.
    x = np.concatenate([np.arange(50.0), np.arange(50.0) - 0.5])
    y = np.array([0] * 50 + [1] * 50, dtype=np.int8)
    p, _ = pts(x, y)
    ch = choose(p, CriterionSpec("target_fpr", {"alpha": 0.001}))
    assert ch.feasible is False
    assert (p.fpr[ch.index], p.tpr[ch.index]) == (0.0, 0.0)  # trivial point applied (P9)
    assert ch.nearest_achievable is not None and p.fpr[ch.nearest_achievable] == 0.02
    assert ch.message == "No threshold reaches FPR ≤ 0.1%. The nearest achievable is 2.0%."


def test_feasible_when_top_rows_are_positive() -> None:
    x = np.arange(100.0)
    y = (x >= 95).astype(np.int8)
    p, _ = pts(x, y)
    ch = choose(p, CriterionSpec("target_fpr", {"alpha": 0.001}))
    assert ch.feasible and p.tpr[ch.index] == 1.0 and p.fpr[ch.index] == 0.0


def test_alpha_one_picks_full_tpr() -> None:
    rng = np.random.default_rng(1)
    y = rng.integers(0, 2, 50).astype(np.int8)
    p, _ = pts(rng.normal(size=50), y)
    assert p.tpr[choose(p, CriterionSpec("target_fpr", {"alpha": 1.0})).index] == 1.0


def test_unmet_target_tpr_applies_everything_positive() -> None:
    # TPR = 1 is reached only by calling everything positive (FPR = 1): unmet (N12).
    p = ConfusionPoints.from_arrays(np.array([0, 1, 2]), np.array([0, 5, 10]), 2, 10)
    ch = choose(p, CriterionSpec("target_tpr", {"beta": 1.0}))
    assert ch.feasible is False and ch.index == 2  # everything-positive point applied
    assert ch.nearest_achievable == 1
    assert ch.message == "No threshold reaches TPR ≥ 100.0%. The nearest achievable is 50.0%."
    # With a non-trivial point at TPR = 1 the target is met there.
    p2 = ConfusionPoints.from_arrays(np.array([0, 1, 2, 2]), np.array([0, 1, 5, 10]), 2, 10)
    ch2 = choose(p2, CriterionSpec("target_tpr", {"beta": 1.0}))
    assert ch2.feasible and ch2.index == 2
