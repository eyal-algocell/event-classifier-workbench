"""M5 review fixes: each test reproduces one finding."""

from __future__ import annotations

import json
import math

import numpy as np
import pytest

from ecw.core.split import SplitConfig, SplitMode, kfold, split
from ecw.core.split_checks import duplicates_across_parts, feature_drift, prevalence_drift
from ecw.core.split_history import SplitHistory
from ecw.core.testlock import TestLock

Y = (np.random.default_rng(0).random(300) < 0.4).astype(np.int8)
R = split(SplitConfig(seed=1), Y)


# 1: grouped k-fold
def test_grouped_kfold_needs_enough_groups() -> None:
    groups = np.repeat([0, 1, 2], 100)
    with pytest.raises(ValueError, match="groups"):
        kfold(R, Y, 5, groups=groups, seed=1)


def test_grouped_kfold_is_stratified_by_group_class() -> None:
    y = np.repeat([1, 1, 0, 0, 0, 0], 50).astype(np.int8)  # 6 single-class groups
    groups = np.repeat(np.arange(6), 50)
    r = split(SplitConfig(train=70, validation=15, test=15, seed=2), y)
    r = type(r)(r.config, np.zeros(300, dtype=np.int8))  # all rows in Train for this test
    folds = kfold(r, y, 2, groups=groups, seed=1)
    for _, hold in folds:
        assert (y[hold] == 1).any() and (y[hold] == 0).any()


def test_grouped_kfold_refuses_a_one_class_fold() -> None:
    y = np.repeat([1, 0, 0, 0], 50).astype(np.int8)  # one positive group only
    groups = np.repeat(np.arange(4), 50)
    r = type(R)(R.config, np.zeros(200, dtype=np.int8))
    with pytest.raises(ValueError, match="class"):
        kfold(r, y, 2, groups=groups, seed=1)


# 2: the log uses the active split version
def test_history_evaluate_uses_active_version() -> None:
    h, lock = SplitHistory(), TestLock()
    h.confirm(split(SplitConfig(seed=1), Y), lock)
    h.confirm(split(SplitConfig(seed=2), Y), lock)  # replaces version 1
    h.evaluate(lock, "cfg", {}, lambda: {"tpr": 1.0})
    assert lock.entries[0].split_version == h.active.number == 2
    h.confirm(split(SplitConfig(seed=3), Y), lock)
    assert [v.number for v in h.versions] == [2, 3]


def test_unknown_split_version_rejected() -> None:
    h, lock = SplitHistory(), TestLock()
    h.confirm(split(SplitConfig(seed=1), Y), lock)
    with pytest.raises(LookupError):
        h.get(99)


def test_active_pointer_can_move_back() -> None:
    h, lock = SplitHistory(), TestLock()
    h.confirm(split(SplitConfig(seed=1), Y), lock)
    h.evaluate(lock, "cfg", {}, lambda: {"tpr": 1.0})
    h.confirm(split(SplitConfig(seed=2), Y), lock)
    h.activate(1)  # undo moves the pointer; versions are kept
    assert h.active.number == 1 and [v.number for v in h.versions] == [1, 2]


# 3: logged results cannot be changed afterwards; 9: JSON-safe
def test_logged_results_are_a_snapshot() -> None:
    lock = TestLock()
    r1 = lock.evaluate(
        "a",
        {"t": np.float64(1.5)},
        lambda: {"m": {"x": 1}, "tpr": np.float64(0.9)},
        split_version=1,
    )
    r2 = lock.evaluate("b", {}, lambda: {"tpr": 0.8}, split_version=1)
    r1["m"]["x"] = 999
    r2["warnings"].append("tampered")
    assert lock.entries[0].results["m"]["x"] == 1
    assert lock.entries[1].results["warnings"] == ["test_reused"]
    json.dumps(lock.to_json())  # numpy scalars were normalised


# 4, 5: degenerate parts
def test_prevalence_zero_is_not_a_crash() -> None:
    y0 = np.zeros(100, dtype=np.int8)
    a = np.array([0] * 60 + [1] * 20 + [2] * 20, dtype=np.int8)
    assert prevalence_drift(a, y0).status == "not_applicable"


def test_empty_part_is_not_reported_as_pass() -> None:
    a = np.array([0] * 80 + [1] * 20, dtype=np.int8)  # no Test rows
    y = np.array([0, 1] * 50, dtype=np.int8)
    assert prevalence_drift(a, y).status == "error"
    X = np.random.default_rng(1).normal(size=(100, 3))
    assert feature_drift(a, X, ["a", "b", "c"]).status == "not_applicable"


# 6: -0.0 equals 0.0
def test_negative_zero_duplicates() -> None:
    X = np.array([[0.0, 1.0], [5.0, 6.0], [-0.0, 1.0]])
    a = np.array([0, 1, 2], dtype=np.int8)
    assert duplicates_across_parts(a, X).details["count"] == 1


# 7: NaN shares and k
@pytest.mark.parametrize("bad", [{"train": math.nan}, {"k": 1}, {"k": 2.5}])
def test_invalid_config(bad: dict) -> None:  # type: ignore[type-arg]
    kw = {"train": 60.0, "validation": 20.0, "test": 20.0, **bad}
    with pytest.raises(ValueError):
        SplitConfig(mode=SplitMode.STRATIFIED, **kw)


# 8: test_reused is a catalogued warning
def test_test_reused_warning_text() -> None:
    from ecw.core.warnings import test_reused

    w = test_reused(2)
    assert w.key == "test_reused" and w.severity == "warning"
    assert w.text == "Repeated test evaluations bias the result. Use validation to compare options."
