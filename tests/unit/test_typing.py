"""M2-T04: column typing (REQ-4-07, V8)."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from ecw.core.mapping import parse_numeric, type_column


def col(values: list[str]) -> pd.Series:
    return pd.Series(values, dtype=str)


def test_numeric_at_95_percent() -> None:
    assert type_column(col(["1.5"] * 95 + ["x"] * 5)).numeric is True
    assert type_column(col(["1.5"] * 94 + ["x"] * 6)).numeric is False


def test_missing_cells_excluded_from_denominator() -> None:
    values = ["1"] * 19 + ["bad"] + ["", "NaN", "null", "NULL", " nan "] * 20
    t = type_column(col(values))
    assert t.n_missing == 100
    assert t.numeric is True  # 19 of 20 non-missing cells parse: exactly 95%


def test_non_numeric_examples() -> None:
    values = ["1", "a", "2", "b", "a", "c", "d", "e", "f"] + ["3"] * 200
    t = type_column(col(values), row_ids=np.arange(2, 2 + len(values)))
    assert t.non_numeric_examples == [("a", 3), ("b", 5), ("c", 7), ("d", 8), ("e", 9)]
    assert t.n_non_numeric == 7


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("inf", math.inf),
        ("-inf", -math.inf),
        ("Infinity", math.inf),
        ("+INF", math.inf),
        ("-Infinity", -math.inf),
    ],
)
def test_inf_tokens_parse(token: str, expected: float) -> None:
    values, missing, bad = parse_numeric(col([token]))
    assert values[0] == expected and not missing[0] and not bad[0]


def test_na_string_is_non_numeric_not_missing() -> None:
    # "N/A" is a V8 non-numeric string; only "", NaN and null are missing tokens (spec V5).
    values, missing, bad = parse_numeric(col(["N/A", "", "2"]))
    assert list(missing) == [False, True, False]
    assert list(bad) == [True, False, False]
    assert values[2] == 2.0 and math.isnan(values[0]) and math.isnan(values[1])


def test_whitespace_and_signs() -> None:
    values, missing, bad = parse_numeric(col([" 1.5 ", "-0.0", "+3", "1e300", "5e-324"]))
    assert not bad.any() and not missing.any()
    assert values[0] == 1.5 and math.copysign(1, values[1]) == -1.0
    assert values[3] == 1e300 and values[4] == 5e-324


def test_all_missing_column_is_not_numeric() -> None:
    t = type_column(col(["", "NaN", "null"]))
    assert t.numeric is False and t.n_missing == 3


def test_distinct_values_after_trim_and_casefold() -> None:
    t = type_column(col([" Yes", "yes", "NO", "no ", ""]))
    assert t.distinct == {"yes", "no"}


def _parse_reference(cells: pd.Series) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The parsing rules written out cell by cell: trim, then missing tokens, infinity
    tokens, else a number or non-numeric."""
    from ecw.core.mapping import _NEG_INF, _POS_INF, MISSING_TOKENS

    vals, miss, bad = [], [], []
    for c in cells.astype(str):
        s = c.strip()
        low = s.lower()
        if low in MISSING_TOKENS:
            vals.append(np.nan), miss.append(True), bad.append(False)
        elif low in _POS_INF or low in _NEG_INF:
            vals.append(np.inf if low in _POS_INF else -np.inf)
            miss.append(False), bad.append(False)
        else:
            v = pd.to_numeric(pd.Series([s]), errors="coerce").iloc[0]
            vals.append(float(v)), miss.append(False), bad.append(bool(np.isnan(v)))
    return np.array(vals, dtype=float), np.array(miss, dtype=bool), np.array(bad, dtype=bool)


@pytest.mark.parametrize("seed", range(25))
def test_parse_numeric_matches_its_definition(seed: int) -> None:
    import random

    rnd = random.Random(seed)
    pool = ["1.5", " 1.5 ", "-0.0", "+3", "1e300", "5e-324", "", " ", "nan", "NaN", "NULL",
            "inf", "-inf", "Infinity", " -INF", "abc", "1,5", "0x10", "7", "  ", "1e999",
            "nan "]  # fmt: skip
    cells = pd.Series([rnd.choice(pool) for _ in range(rnd.randint(0, 60))], dtype=object)
    got = parse_numeric(cells)
    want = _parse_reference(cells)
    for g, w in zip(got, want, strict=True):
        np.testing.assert_array_equal(g, w)
