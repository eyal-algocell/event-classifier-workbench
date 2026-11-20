"""Regression tests for the M7 independent review findings."""

from __future__ import annotations

import csv
import io
import math

import numpy as np
import pandas as pd
import pytest

from ecw.core.criteria import CriterionSpec
from ecw.core.deploy import LinearModel, Term
from ecw.core.errors import check_part, contribution_baseline, contributions, error_csv, error_table
from ecw.core.format import format_sig3
from ecw.core.models.fitted import fit_and_freeze
from ecw.core.parts import TestLocked
from ecw.core.preprocess import Transform
from ecw.core.rules import BandRule, ThresholdRule
from ecw.core.testlock import TestLock

X = np.array([[1.0], [5.0], [9.0]])
Y = np.array([0, 1, 1], dtype=np.int8)
IDS = np.array([2, 3, 4])
RULE = ThresholdRule("upper", 5.0)
CFG = {"rule": "x >= 5"}


def _lock(version: int = 1, config: dict | None = None) -> TestLock:
    lock = TestLock()
    lock.evaluate("cfg", config or CFG, lambda: {"auc": 0.8}, split_version=version)
    return lock


# 1. The lock checks split version and configuration, not only the name -----------------


def test_test_rows_need_same_split_version() -> None:
    with pytest.raises(TestLocked):
        check_part("test", _lock(version=1), "cfg", config=CFG, split_version=2)
    check_part("test", _lock(version=2), "cfg", config=CFG, split_version=2)


def test_test_rows_need_same_configuration() -> None:
    with pytest.raises(TestLocked):
        check_part("test", _lock(), "cfg", config={"rule": "x >= 6"}, split_version=1)


def test_error_table_passes_config_and_version_to_the_lock() -> None:
    lock = _lock()
    t = error_table(
        RULE,
        X,
        Y,
        IDS,
        ["x"],
        train_std=1.0,
        feature="x",
        part="test",
        lock=lock,
        config_name="cfg",
        config=CFG,
        split_version=1,
    )
    assert len(t.tabs["all"]) == 3
    with pytest.raises(TestLocked):
        error_table(
            RULE,
            X,
            Y,
            IDS,
            ["x"],
            train_std=1.0,
            feature="x",
            part="test",
            lock=lock,
            config_name="cfg",
            config=CFG,
            split_version=2,
        )


# 2. Part names are normalized and validated ---------------------------------------------


@pytest.mark.parametrize("part", ["Test", "TEST", " test "])
def test_test_part_spelling_cannot_bypass_the_lock(part: str) -> None:
    with pytest.raises(TestLocked):
        check_part(part, None, None)


def test_unknown_part_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown part"):
        check_part("holdout", None, None)


# 3. CSV header goes through the formula guard -------------------------------------------


def test_csv_header_is_guarded() -> None:
    t = error_table(
        RULE,
        X,
        Y,
        IDS,
        ["=cmd|' /C calc'!A0"],
        train_std=1.0,
        feature="=cmd|' /C calc'!A0",
        metadata={"@meta": ["a", "b", "c"]},
    )
    header = next(csv.reader(io.StringIO(error_csv(t, "all").decode("utf-8-sig"))))
    assert "'=cmd|' /C calc'!A0" in header and "'@meta" in header


# Minor findings ---------------------------------------------------------------------------


def test_newline_led_text_is_guarded_and_missing_like_values_are_empty() -> None:
    t = error_table(
        RULE,
        X,
        Y,
        IDS,
        ["x"],
        train_std=1.0,
        feature="x",
        metadata={"m": ["\n=2", pd.NA, pd.NaT]},
    )
    body = list(csv.reader(io.StringIO(error_csv(t, "all").decode("utf-8-sig"))))[1:]
    cells = {r[t.columns.index("m")] for r in body}
    assert cells == {"'\n=2", ""}


def test_lengths_must_agree() -> None:
    with pytest.raises(ValueError, match="rows"):
        error_table(RULE, X, Y[:2], IDS, ["x"], train_std=1.0, feature="x")
    with pytest.raises(ValueError, match="rows"):
        error_table(RULE, X, Y, IDS[:2], ["x"], train_std=1.0, feature="x")


@pytest.mark.parametrize("std", [0.0, -1.0, float("nan")])
def test_train_std_must_be_positive(std: float) -> None:
    with pytest.raises(ValueError, match="standard deviation"):
        error_table(RULE, X, Y, IDS, ["x"], train_std=std, feature="x")


def test_unfrozen_linear_model_is_refused() -> None:
    m = LinearModel(
        ("x",), {"x": Transform.identity()}, {"x": 0.0}, (Term("linear", ("x",), 1.0),), 0.0
    )
    with pytest.raises(ValueError, match="threshold"):
        error_table(m, X, Y, IDS, ["x"], train_std=1.0)


def test_no_negative_zero_margins() -> None:
    t = error_table(ThresholdRule("lower", 5.0), X, Y, IDS, ["x"], train_std=1.0, feature="x")
    r = next(r for r in t.tabs["all"] if r["row_id"] == 3)
    assert math.copysign(1.0, r["margin"]) == 1.0
    out = error_table(BandRule("outside", 5.0, 9.0), X, Y, IDS, ["x"], train_std=1.0, feature="x")
    assert all(math.copysign(1.0, r["margin"]) == 1.0 for r in out.tabs["all"] if r["margin"] == 0)


def test_format_sig3_infinite_and_docstring_example() -> None:
    assert format_sig3(1234.5) == "1230"
    assert format_sig3(math.inf) == "∞" and format_sig3(-math.inf) == "−∞"


def test_fitted_model_sum_identity_with_log_transform_and_missing_values() -> None:
    rng = np.random.default_rng(5)
    n = 600
    Xf = np.column_stack([rng.lognormal(size=n), rng.normal(size=n), rng.normal(size=n)])
    yv = (np.log(Xf[:, 0]) + Xf[:, 1] + rng.normal(size=n) > 0).astype(np.int8)
    Xf[rng.random(n) < 0.15, 1] = np.nan
    tr = np.arange(n) < 400
    names = ["a", "b", "c"]
    fm = fit_and_freeze(
        "logistic",
        Xf[tr],
        yv[tr],
        Xf[~tr],
        yv[~tr],
        names,
        CriterionSpec("youden"),
        seed=0,
        settings={"C": 1.0},
        pre_opts={
            "transforms": {"a": ("log", {})},
            "missing_indicator": True,
            "pairs": "all",
            "squares": True,
        },
    )
    base = contribution_baseline(fm.model, Xf[tr], names)
    for row in Xf[~tr][:80]:
        c = contributions(fm.model, row, names, base)
        assert c is not None
        # reference row: present features at their Train mean (original units: exp for log),
        # missing features left missing so the model imputes them exactly as for the row
        ref = np.array(
            [
                math.exp(base["a"]) if not math.isnan(row[0]) else np.nan,
                base["b"] if not math.isnan(row[1]) else np.nan,
                base["c"] if not math.isnan(row[2]) else np.nan,
            ]
        )
        want = float(fm.model.score(row[None, :])[0] - fm.model.score(ref[None, :])[0])
        assert sum(d["value"] for d in c) == pytest.approx(want, abs=1e-9)
        if math.isnan(row[1]):
            by = {d["term"]: d for d in c}
            assert by["b"]["value"] == 0.0 and by["b"]["imputed"]
