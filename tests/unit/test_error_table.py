"""M7-T01: error table (REQ-9.3-01..03). Expected rows are worked out by hand."""

from __future__ import annotations

import math

import numpy as np
import pytest

from ecw.core.deploy import LinearModel, Term
from ecw.core.errors import COLUMNS, error_table
from ecw.core.parts import TestLocked
from ecw.core.preprocess import Transform
from ecw.core.rule_model import Condition, RuleModel
from ecw.core.rules import BandRule, ThresholdRule
from ecw.core.testlock import TestLock

# 12 rows, rule "x >= 5", Train std of the score 2.0 → δ = 0.25 · 2.0 = 0.5
XV = np.array([1, 2, 4.6, 4.9, 5, 5.3, 6, 7, 8, 9, 3, 5.6], dtype=float)
Y = np.array([0, 1, 1, 0, 1, 0, 1, 1, 0, 1, 0, 0], dtype=np.int8)
ROW_IDS = np.arange(2, 14)  # header is file row 1 (N24)
X = np.column_stack([XV, XV * 10])
NAMES = ["x", "z"]
RULE = ThresholdRule("upper", 5.0)


def _table(**kw: object) -> object:
    return error_table(RULE, X, Y, ROW_IDS, NAMES, train_std=2.0, feature="x", **kw)


def test_tabs() -> None:
    t = _table()
    ids = {k: sorted(r["row_id"] for r in v) for k, v in t.tabs.items()}
    assert ids["fp"] == [7, 10, 13]  # 5.3, 8, 5.6 predicted event, label 0
    assert ids["fn"] == [3, 4]  # 2, 4.6 missed events
    assert ids["near"] == [4, 5, 6, 7]  # |x − 5| ≤ 0.5: 4.6, 4.9, 5, 5.3 (right or wrong)
    assert ids["all"] == list(range(2, 14))
    assert t.delta == pytest.approx(0.5)


def test_delta_is_adjustable() -> None:
    t = _table(delta=0.4)  # 0.8 in score units
    assert sorted(r["row_id"] for r in t.tabs["near"]) == [4, 5, 6, 7, 13]


def test_columns() -> None:
    meta = {"site": ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l"]}
    t = _table(metadata=meta)
    assert t.columns == [*COLUMNS, "x", "z", "site"]
    assert COLUMNS == ["row_id", "label", "prediction", "score", "margin", "margin_train_std"]
    r = next(r for r in t.tabs["all"] if r["row_id"] == 13)
    assert r["label"] == 0 and r["prediction"] is True
    assert r["score"] == 5.6 and r["margin"] == pytest.approx(0.6)
    assert r["margin_train_std"] == pytest.approx(0.3)
    assert r["x"] == 5.6 and r["z"] == 56.0 and r["site"] == "l"


def test_sort() -> None:
    t = _table()
    assert [r["row_id"] for r in t.tabs["fp"]] == [10, 13, 7]  # |margin| 3.0, 0.6, 0.3
    m = [abs(r["margin"]) for r in t.tabs["all"]]
    assert m == sorted(m, reverse=True)


def test_lower_direction_margin_sign() -> None:
    t = error_table(ThresholdRule("lower", 5.0), X, Y, ROW_IDS, NAMES, train_std=2.0, feature="x")
    r = next(r for r in t.tabs["all"] if r["row_id"] == 2)  # x = 1: predicted, 4 inside
    assert r["prediction"] is True and r["margin"] == pytest.approx(4.0)


def test_band_uses_distance_to_nearest_edge() -> None:
    band = BandRule("inside", 4.0, 6.0)
    t = error_table(band, X, Y, ROW_IDS, NAMES, train_std=2.0, feature="x")
    by = {r["row_id"]: r for r in t.tabs["all"]}
    assert by[6]["margin"] == pytest.approx(1.0)  # x = 5, 1 from either edge, inside
    assert by[7]["margin"] == pytest.approx(0.7)  # x = 5.3, 0.7 from the upper edge
    assert by[2]["margin"] == pytest.approx(-3.0)  # x = 1, outside, 3 below the lower edge
    assert by[11]["margin"] == pytest.approx(-3.0)  # x = 9, 3 above the upper edge
    out = error_table(
        BandRule("outside", 4.0, 6.0), X, Y, ROW_IDS, NAMES, train_std=2.0, feature="x"
    )
    assert {r["row_id"]: r for r in out.tabs["all"]}[2]["margin"] == pytest.approx(3.0)


def test_linear_model_margin_is_score_minus_threshold() -> None:
    m = LinearModel(
        ("x", "z"),
        {"x": Transform.identity(), "z": Transform.identity()},
        {"x": 0.0, "z": 0.0},
        (Term("linear", ("x",), 2.0), Term("linear", ("z",), 0.0)),
        -1.0,
        9.0,
    )
    t = error_table(m, X, Y, ROW_IDS, NAMES, train_std=4.0)
    by = {r["row_id"]: r for r in t.tabs["all"]}
    assert by[6]["score"] == pytest.approx(9.0) and by[6]["margin"] == pytest.approx(0.0)
    assert by[6]["prediction"] is True
    assert sorted(r["row_id"] for r in t.tabs["near"]) == [4, 5, 6, 7]  # |2x − 10| ≤ 1


def test_rule_model_has_no_score() -> None:
    rm = RuleModel([[Condition("x", ">=", 5.0)]], ("x", "z"))
    t = error_table(rm, X, Y, ROW_IDS, NAMES, train_std=1.0)
    assert sorted(r["row_id"] for r in t.tabs["fp"]) == [7, 10, 13]
    assert t.tabs["near"] == []
    assert all(math.isnan(r["margin"]) for r in t.tabs["all"])


def test_missing_feature_value_row() -> None:
    Xm = X.copy()
    Xm[0, 0] = np.nan
    t = error_table(RULE, Xm, Y, ROW_IDS, NAMES, train_std=2.0, feature="x")
    r = next(r for r in t.tabs["all"] if r["row_id"] == 2)
    assert r["prediction"] is False and math.isnan(r["margin"])
    assert t.tabs["all"][-1]["row_id"] == 2  # NaN margins sort last


def test_test_part_needs_logged_evaluation() -> None:
    lock = TestLock()
    with pytest.raises(TestLocked):
        _table(part="test", lock=lock, config_name="rule x>=5", split_version=1)
    lock.evaluate("other config", {}, lambda: {"auc": 0.8}, split_version=1)
    with pytest.raises(TestLocked):
        _table(part="test", lock=lock, config_name="rule x>=5", split_version=1)
    lock.evaluate("rule x>=5", {}, lambda: {"auc": 0.8}, split_version=1)
    assert (
        len(_table(part="test", lock=lock, config_name="rule x>=5", split_version=1).tabs["all"])
        == 12
    )


def test_test_part_without_lock_is_refused() -> None:
    with pytest.raises(TestLocked):
        _table(part="test")
