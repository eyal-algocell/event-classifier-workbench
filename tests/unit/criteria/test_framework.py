"""M3-T12: criterion framework (REQ-5.3-12 engine half, N13, N14)."""

from __future__ import annotations

import numpy as np
import pytest

from ecw.core.band import band_front
from ecw.core.criteria import CRITERIA, ConfusionPoints, CriterionSpec, choose, register
from ecw.core.roc import confusion_curve


def test_points_from_curve_band_and_arrays() -> None:
    x = np.array([1.0, 2.0, 3.0, 4.0])
    y = np.array([0, 1, 0, 1], dtype=np.int8)
    c = ConfusionPoints.from_curve(confusion_curve(x, y, "upper"))
    b = ConfusionPoints.from_band(band_front(x, y, "inside"))
    a = ConfusionPoints.from_arrays(np.array([0, 1, 2]), np.array([0, 0, 2]), 2, 2)
    for p in (c, b, a):
        assert p.tp.shape == p.fp.shape and (p.P, p.N) == (2, 2)
    assert c.thresholds is not None and b.edges is not None


def test_choice_fields() -> None:
    p = ConfusionPoints.from_arrays(np.array([0, 3, 4]), np.array([0, 1, 4]), 4, 4)
    ch = choose(p, CriterionSpec("youden"))
    assert (ch.index, ch.feasible, ch.criterion) == (1, True, "youden")
    assert ch.value == pytest.approx(0.75 - 0.25)
    assert ch.nearest_achievable is None and ch.params == {}


def test_tie_break_order() -> None:
    # J ties at 0.5 for points 1, 2, 3; then lower FPR -> 1 and 2 (fpr 0.25); then higher
    # TPR -> 2; point 4 has the same J, FPR and TPR as 2: the more conservative (earlier) wins.
    tp = np.array([0, 3, 3, 4, 3, 4])
    fp = np.array([0, 1, 1, 2, 1, 4])
    p = ConfusionPoints.from_arrays(tp, fp, 4, 4)
    j = tp / 4 - fp / 4
    assert sorted(np.flatnonzero(np.isclose(j, j.max()))) == [1, 2, 3, 4]
    assert choose(p, CriterionSpec("youden")).index == 1


def test_unknown_criterion_lists_valid_names() -> None:
    p = ConfusionPoints.from_arrays(np.array([0, 1]), np.array([0, 1]), 1, 1)
    with pytest.raises(ValueError, match="youden"):
        choose(p, CriterionSpec("nope"))


def test_registering_a_criterion_takes_one_function() -> None:
    @register("tpr_only_test", maximize=True)
    def tpr_only(p: ConfusionPoints, params: dict) -> tuple[np.ndarray, np.ndarray]:  # type: ignore[type-arg]
        return p.tpr, np.ones(len(p.tp), dtype=bool)

    try:
        p = ConfusionPoints.from_arrays(np.array([0, 1, 2]), np.array([0, 1, 2]), 2, 2)
        assert choose(p, CriterionSpec("tpr_only_test")).index == 2
    finally:
        CRITERIA.pop("tpr_only_test")


def test_all_spec_criteria_registered() -> None:
    assert {
        "youden",
        "closest_01",
        "target_fpr",
        "target_tpr",
        "target_precision",
        "max_fbeta",
        "min_cost",
        "eer",
        "max_mcc",
        "max_balanced_accuracy",
        "manual",
    } <= set(CRITERIA)
