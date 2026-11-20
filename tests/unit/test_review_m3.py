"""M3 review fixes: each test reproduces one finding."""

from __future__ import annotations

import math

import numpy as np
import pytest

from ecw.core.criteria import ConfusionPoints, CriterionSpec, choose, snap
from ecw.core.dataset import HandlingChoices, prepare
from ecw.core.ranking import rank_features
from ecw.core.roc import confusion_curve
from ecw.core.rules import BandRule, ThresholdRule
from tests.unit.validate.helpers import table

Y10 = np.array([0, 1] * 5, dtype=np.int8)


# 1: all-NaN scores (max_mcc on a constant feature) must not crash
@pytest.mark.parametrize("name", ["max_mcc", "max_fbeta"])
def test_undefined_scores_do_not_crash(name: str) -> None:
    p = ConfusionPoints.from_curve(confusion_curve(np.ones(10), Y10, "upper"))
    ch = choose(p, CriterionSpec(name, {"beta": 1.0} if name == "max_fbeta" else {}))
    assert 0 <= ch.index < len(p.tp)
    if name == "max_mcc":
        assert ch.feasible is False and ch.message == "MCC is not defined for any threshold here."


# 2: N12 — constraints met only with TPR = 0 (or FPR = 1 for a TPR target) are unmet
def test_target_fpr_met_only_with_zero_tpr_is_unmet() -> None:
    x = np.array([10.0, 9.0, 5.0] + list(np.arange(19.0)))
    y = np.array([0, 0, 1] + [0] * 19, dtype=np.int8)
    p = ConfusionPoints.from_curve(confusion_curve(x, y, "upper"))
    ch = choose(p, CriterionSpec("target_fpr", {"alpha": 0.06}))
    assert ch.feasible is False and p.tpr[ch.index] == 0.0
    assert ch.message is not None and ch.nearest_achievable is not None
    assert p.tpr[ch.nearest_achievable] > 0


def test_target_tpr_met_only_at_fpr_one_is_unmet() -> None:
    x = np.array([5.0, 4.0, 1.0, 0.0])
    y = np.array([0, 0, 1, 1], dtype=np.int8)
    p = ConfusionPoints.from_curve(confusion_curve(x, y, "upper"))
    ch = choose(p, CriterionSpec("target_tpr", {"beta": 0.5}))
    assert ch.feasible is False and ch.message is not None


# 3: N17 — pAUC uses the target FPR when one is set
def test_ranking_pauc_follows_target_fpr() -> None:
    rng = np.random.default_rng(0)
    y = ["1", "0"] * 100
    x = [f"{v:.4f}" for v in rng.normal(size=200) + np.array([1, 0] * 100)]
    t, m = table(y, x=x)
    row = rank_features(prepare(t, m, HandlingChoices()), target_fpr=0.01)[0]
    assert row["pauc"]["alpha"] == 0.01 and row["target_fpr_used"] == 0.01


# 4: upper rule at adjacent floats prints a plain number
def test_upper_rule_at_adjacent_floats() -> None:
    x = np.array([1.0, float(np.nextafter(1.0, 2.0))])
    c = confusion_curve(x, np.array([0, 1], dtype=np.int8), "upper")
    text = ThresholdRule.from_data("upper", float(c.thresholds[1]), x).text("f")
    assert "np." not in text and float(text.split()[-1]) == x[1]


# 5: band text is exact and collapses infinite edges
def test_band_text_separates_data() -> None:
    x = np.array([1.0, 1.0000001, 1.0000002, 2.0, 2.5])
    r = BandRule.from_data("inside", 1.00000015, 2.25, x)
    a = float(r.text("x").split(" ≤ ")[0])
    assert 1.0000001 < a < 1.0000002


@pytest.mark.parametrize(
    ("rule", "text"),
    [
        (BandRule("inside", -math.inf, 2.0), "x ≤ 2"),
        (BandRule("inside", 1.0, math.inf), "x ≥ 1"),
        (BandRule("outside", -math.inf, 2.0), "x > 2"),
        (BandRule("outside", 1.0, math.inf), "x < 1"),
        (BandRule("inside", -math.inf, math.inf), "always true"),
        (BandRule("outside", -math.inf, math.inf), "never true"),
    ],
)
def test_band_text_with_infinite_edges(rule: BandRule, text: str) -> None:
    assert rule.text("x") == text


# 6: snapping inside the data range never jumps to an infinite threshold
def test_snap_near_the_top_of_the_data() -> None:
    c = confusion_curve(np.array([0.0, 9.0, 10.0]), np.array([0, 1, 1], dtype=np.int8), "upper")
    k = snap(c, 9.9)
    assert c.thresholds[k] == 9.5
    assert snap(c, 10.5) == 0  # above every value: nothing positive
    lower = confusion_curve(np.array([0.0, 9.0, 10.0]), np.array([1, 0, 0], dtype=np.int8), "lower")
    assert lower.thresholds[snap(lower, 0.2)] == 4.5
    assert np.isinf(lower.thresholds[snap(lower, -1.0)])


# 13: manual index out of range is a clear error
@pytest.mark.parametrize("index", [-1, 99])
def test_manual_index_out_of_range(index: int) -> None:
    p = ConfusionPoints.from_curve(confusion_curve(np.arange(10.0), Y10, "upper"))
    with pytest.raises(ValueError, match="index"):
        choose(p, CriterionSpec("manual", {"index": index}))


def test_lower_rule_at_adjacent_floats_prints_exactly() -> None:
    # Found by Hypothesis: the threshold equals a data value, so a rounding would merge
    # the two values.
    x = np.array([-1e9, float(np.nextafter(-1e9, 0.0))])
    c = confusion_curve(x, np.array([1, 0], dtype=np.int8), "lower")
    t = float(c.thresholds[1])
    rule = ThresholdRule.from_data("lower", t, x)
    printed = float(rule.text("v").split()[-1])
    assert np.array_equal(ThresholdRule("lower", printed).predict(x), rule.predict(x))
