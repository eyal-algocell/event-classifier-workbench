"""M2-T09: V9 constant features, V10 duplicate rows (V9, V10, E4)."""

from __future__ import annotations

import numpy as np

from ecw.core.dataset import HandlingChoices, prepare
from ecw.core.validate import Severity, excluded_from_ranking, validate
from tests.unit.validate.helpers import table

RNG = np.random.default_rng(3)


def labels(n: int) -> list[str]:
    return ["1", "0"] * (n // 2)


def cells(n: int) -> list[str]:
    return [f"{v:.6f}" for v in RNG.normal(size=n)]


def test_v9_boundaries() -> None:
    for n_same, fires in ((1000, True), (991, True), (990, False)):
        c = ["5"] * n_same + [str(100 + i) for i in range(1000 - n_same)]  # distinct from 5
        t, m = table(labels(1000), x=cells(1000), c=c)
        v9 = validate(t, m).by_rule("V9")
        assert (v9 is not None) is fires, n_same
        if fires:
            assert v9.severity == Severity.WARNING and v9.columns == ("c",)


def test_v9_feature_excluded_from_ranking_but_kept() -> None:
    t, m = table(labels(100), x=cells(100), c=["5"] * 100)
    report = validate(t, m)
    assert excluded_from_ranking(report) == {"c"}
    assert "c" in prepare(t, m, HandlingChoices()).features


def test_v10_count() -> None:
    x, z = cells(100), cells(100)
    lab = labels(100)
    rows = list(zip(lab, x, z, strict=True)) + [(lab[i], x[i], z[i]) for i in (1, 2, 2, 5)]
    t, m = table([r[0] for r in rows], x=[r[1] for r in rows], z=[r[2] for r in rows])
    v10 = validate(t, m).by_rule("V10")
    assert v10 is not None and v10.severity == Severity.WARNING and v10.rows == 4
    assert prepare(t, m, HandlingChoices()).y.size == 104  # duplicates are kept


def test_v10_label_must_match() -> None:
    t, m = table(["1", "0", "1", "0"] * 10, x=["1.0", "1.0", "2.0", "2.0"] * 10)
    v10 = validate(t, m).by_rule("V10")
    assert v10 is not None and v10.rows == 36  # 40 rows, 4 distinct (label, x) pairs


def test_v10_nan_positions_compare_equal() -> None:
    t, m = table(["1", "1", "0", "0"] * 10, x=["", "NaN", "3", "4"] * 10, z=["7"] * 40)
    v10 = validate(t, m).by_rule("V10")
    assert v10 is not None and v10.rows == 37  # ("1", missing, 7) repeats 20 times


def test_v10_numeric_text_compared_as_numbers() -> None:
    # "1.0" and "1.00" are the same number, so each class collapses to one distinct row.
    t, m = table(["1"] * 20 + ["0"] * 20, x=["1.0", "1.00"] * 20)
    assert m.label == "label" and m.features == ("x",)
    assert validate(t, m).by_rule("V10").rows == 38  # type: ignore[union-attr]
