"""M2-T07: V4, V5 and missing-value policies (V4, V5)."""

from __future__ import annotations

import numpy as np
import pytest

from ecw.core.dataset import HandlingChoices, MissingPolicy, prepare
from ecw.core.validate import Severity, validate
from tests.unit.validate.helpers import table

LABELS = ["1", "0", "", "1", "0", "1", "", "0"]
X = ["1.0", "2.0", "3.0", "", "5.0", "NaN", "7.0", "8.0"]
Z = ["10", "20", "30", "40", "null", "60", "70", "80"]


def setup() -> tuple:  # type: ignore[type-arg]
    return table(LABELS, x=X, z=Z)


def test_v4_rows_dropped() -> None:
    t, m = setup()
    v4 = validate(t, m).by_rule("V4")
    assert v4 is not None and v4.severity == Severity.WARNING and v4.rows == 2
    ds = prepare(t, m, HandlingChoices())
    assert list(ds.row_ids) == [2, 3, 5, 6, 7, 9]  # file rows 4 and 8 had no label
    assert list(ds.y) == [1, 0, 1, 0, 1, 0]


def test_v5_counts_per_feature() -> None:
    t, m = setup()
    v5 = validate(t, m).by_rule("V5")
    assert v5 is not None and v5.severity == Severity.WARNING
    assert v5.details["counts"] == {"x": 2, "z": 1}
    assert set(v5.columns) == {"x", "z"}


def test_v5_policy_exclude_is_per_feature() -> None:
    t, m = setup()
    ds = prepare(t, m, HandlingChoices())
    x = ds.feature("x")
    assert list(x.row_ids) == [2, 3, 6, 9]  # rows with x missing (5, 7) left out for x only
    assert list(x.values) == [1.0, 2.0, 5.0, 8.0]
    assert list(ds.feature("z").row_ids) == [2, 3, 5, 7, 9]  # z keeps row 5, drops row 6


def test_v5_policy_impute_median() -> None:
    t, m = setup()
    ds = prepare(t, m, HandlingChoices(missing={"x": MissingPolicy.IMPUTE_MEDIAN}))
    x = ds.feature("x")
    present = [1.0, 2.0, 5.0, 8.0]  # x among labelled rows
    assert list(x.row_ids) == [2, 3, 5, 6, 7, 9]
    assert x.values[2] == x.values[4] == pytest.approx(float(np.median(present)))


def test_v5_policy_drop_row_is_global() -> None:
    t, m = setup()
    ds = prepare(t, m, HandlingChoices(missing={"x": MissingPolicy.DROP_ROW}))
    assert list(ds.row_ids) == [2, 3, 6, 9]
    # z keeps its own default (exclude), so its missing value at row 6 is left out too.
    assert list(ds.feature("z").row_ids) == [2, 3, 9]


def test_affected_row_counts() -> None:
    t, m = setup()
    ds = prepare(
        t,
        m,
        HandlingChoices(missing={"x": MissingPolicy.DROP_ROW, "z": MissingPolicy.IMPUTE_MEDIAN}),
    )
    assert ds.handling_counts["x"]["drop_row"] == 2
    assert ds.handling_counts["z"]["impute_median"] == 1


def test_matrix_keeps_nan_for_missing() -> None:
    t, m = setup()
    X_, y, rows = prepare(t, m, HandlingChoices()).matrix(["x", "z"])
    # rows 2,3,5,6,7,9: x is missing at rows 5 and 7, z at row 6
    assert X_.shape == (6, 2) and list(rows) == [2, 3, 5, 6, 7, 9]
    assert np.isnan(X_[:, 0]).tolist() == [False, False, True, False, True, False]
    assert np.isnan(X_[:, 1]).tolist() == [False, False, False, True, False, False]


def test_negative_class_is_zero_regardless_of_text() -> None:
    t, m = table(["Yes", "no", "YES", "No"] * 10)
    ds = prepare(t, m, HandlingChoices())
    assert set(np.unique(ds.y)) == {0, 1} and ds.y[0] == 1 and ds.y[1] == 0
