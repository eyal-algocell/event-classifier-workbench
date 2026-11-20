"""M2-T08: V6 infinite values, V7 sentinels, V8 non-numeric strings."""

from __future__ import annotations

import numpy as np

from ecw.core.dataset import HandlingChoices, InfinitePolicy, prepare
from ecw.core.validate import Severity, detect_sentinels, validate
from tests.unit.validate.helpers import table

RNG = np.random.default_rng(7)


def labels(n: int) -> list[str]:
    return ["1", "0"] * (n // 2)


def normal_cells(n: int) -> list[str]:
    return [f"{v:.5f}" for v in RNG.normal(size=n)]


def test_v6_inf() -> None:
    x = normal_cells(100)
    x[3], x[10], x[20] = "inf", "-inf", "Infinity"
    t, m = table(labels(100), x=x)
    v6 = validate(t, m).by_rule("V6")
    assert v6 is not None and v6.severity == Severity.WARNING
    assert v6.details["counts"] == {"x": 3}
    ds = prepare(t, m, HandlingChoices())
    assert ds.feature("x").values.size == 97  # default: treated as missing
    finite = np.array([float(v) for i, v in enumerate(x) if i not in (3, 10, 20)])
    clipped = prepare(t, m, HandlingChoices(infinite={"x": InfinitePolicy.CLIP}))
    xv = clipped.matrix(["x"])[0][:, 0]
    assert xv.size == 100
    assert xv[3] == xv[20] == finite.max() and xv[10] == finite.min()


def test_v7_sentinel() -> None:
    x = normal_cells(1000)
    for i in range(61):  # 6.1% of rows at the minimum
        x[i * 16] = "-999"
    t, m = table(labels(1000), x=x)
    v7 = validate(t, m).by_rule("V7")
    assert v7 is not None and v7.severity == Severity.WARNING
    assert v7.details["sentinels"] == {"x": -999.0} and v7.details["counts"] == {"x": 61}
    assert detect_sentinels(t, m) == {"x": -999.0}
    kept = prepare(t, m, HandlingChoices(), detect_sentinels(t, m))
    assert (kept.feature("x").values == -999.0).sum() == 61  # unconfirmed: values kept
    gone = prepare(t, m, HandlingChoices(sentinel_is_missing={"x": True}), detect_sentinels(t, m))
    assert (gone.feature("x").values == -999.0).sum() == 0
    assert gone.feature("x").values.size == 1000 - 61


def test_v7_not_at_exactly_five_percent() -> None:
    x = normal_cells(1000)
    for i in range(50):  # exactly 5.0%: the rule says more than 5%
        x[i * 20] = "-999"
    t, m = table(labels(1000), x=x)
    assert validate(t, m).by_rule("V7") is None


def test_v7_ignores_poisson_counts() -> None:
    x = [str(v) for v in RNG.poisson(1.5, 1000)]  # zero is ~22% of rows, at the minimum
    t, m = table(labels(1000), x=x)
    assert validate(t, m).by_rule("V7") is None


def test_v7_ignores_two_valued_and_constant_columns() -> None:
    t, m = table(labels(100), x=["0", "1"] * 50, c=["5"] * 100)
    assert validate(t, m).by_rule("V7") is None


def test_v7_at_the_maximum() -> None:
    x = normal_cells(1000)
    for i in range(80):
        x[i * 12] = "99999"
    t, m = table(labels(1000), x=x)
    assert detect_sentinels(t, m) == {"x": 99999.0}


def test_v8_strings() -> None:
    x = normal_cells(200)
    bad = ["N/A", "n/a", "?", "missing", "--", "N/A", "x1", "x2"]
    for i, v in enumerate(bad):
        x[i * 7] = v
    t, m = table(labels(200), x=x)
    v8 = validate(t, m).by_rule("V8")
    assert v8 is not None and v8.severity == Severity.WARNING
    assert v8.details["counts"] == {"x": 8}
    assert [e for e, _ in v8.details["examples"]["x"]] == ["N/A", "n/a", "?", "missing", "--"]
    assert prepare(t, m, HandlingChoices()).feature("x").values.size == 192
