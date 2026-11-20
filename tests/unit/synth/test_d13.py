"""M1-T09: D13 dirty_data (spec §12.2, E1).

Counts are re-derived from the generated cells with plain string checks, not from the
generator's bookkeeping, and must equal what the truth file promises the validator.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from ecw.synth import generate

FEATURES = ["f_d00", "f_d05", "f_d10", "f_d15", "f_d20", "f_d30"]
MISSING_TOKENS = {"", "NaN", "null"}


@pytest.fixture(scope="module")
def d13() -> tuple[pd.DataFrame, dict]:  # type: ignore[type-arg]
    ds = generate("D13")
    return ds.frame, ds.truth


def _is_missing(v: object) -> bool:
    return isinstance(v, str) and v in MISSING_TOKENS


def _is_inf(v: object) -> bool:
    return (isinstance(v, str) and v in {"inf", "-inf"}) or (isinstance(v, float) and math.isinf(v))


def test_shape(d13: tuple[pd.DataFrame, dict]) -> None:  # type: ignore[type-arg]
    frame, truth = d13
    assert len(frame) == 2015 and truth["n"] == 2015
    assert list(frame.columns) == [*FEATURES, "calib_const", "label"]


def test_labels_mixed_case_and_two_missing(d13: tuple[pd.DataFrame, dict]) -> None:  # type: ignore[type-arg]
    frame, truth = d13
    values = set(frame.label)
    assert values == {"Yes", "yes", "YES", "no", "No", "NO", ""}
    assert int((frame.label == "").sum()) == 2
    assert truth["expected"]["findings"]["V4"] == {"fires": True, "rows": 2}
    assert {v.strip().casefold() for v in values if v} == {"yes", "no"}


def test_missing_cells_per_feature(d13: tuple[pd.DataFrame, dict]) -> None:  # type: ignore[type-arg]
    frame, truth = d13
    v5 = truth["expected"]["findings"]["V5"]
    assert v5["fires"] is True
    for col in FEATURES:
        assert int(frame[col].map(_is_missing).sum()) == v5["columns"][col] == 60
    tokens = {v for col in FEATURES for v in frame[col] if _is_missing(v)}
    assert tokens == MISSING_TOKENS


def test_infinite_cells(d13: tuple[pd.DataFrame, dict]) -> None:  # type: ignore[type-arg]
    frame, truth = d13
    v6 = truth["expected"]["findings"]["V6"]
    for col in FEATURES:
        assert int(frame[col].map(_is_inf).sum()) == v6["columns"][col] == 10
    signs = {str(v) for col in FEATURES for v in frame[col] if _is_inf(v)}
    assert signs == {"inf", "-inf"}


def test_sentinel_in_one_column(d13: tuple[pd.DataFrame, dict]) -> None:  # type: ignore[type-arg]
    frame, truth = d13
    v7 = truth["expected"]["findings"]["V7"]
    counts = {c: int((frame[c].map(lambda v: v == -999.0)).sum()) for c in FEATURES}
    assert counts["f_d15"] == 120
    assert v7 == {"fires": True, "columns": {"f_d15": 120}, "value": -999.0}
    assert sum(counts.values()) == 120
    assert 120 / len(frame) > 0.05  # V7 threshold: more than 5% of rows


def test_na_strings(d13: tuple[pd.DataFrame, dict]) -> None:  # type: ignore[type-arg]
    frame, truth = d13
    assert int((frame["f_d20"] == "N/A").sum()) == 20
    assert truth["expected"]["findings"]["V8"] == {"fires": True, "columns": {"f_d20": 20}}


def test_constant_column(d13: tuple[pd.DataFrame, dict]) -> None:  # type: ignore[type-arg]
    frame, truth = d13
    assert frame["calib_const"].nunique() == 1
    assert truth["expected"]["findings"]["V9"] == {"fires": True, "columns": ["calib_const"]}


def test_duplicates(d13: tuple[pd.DataFrame, dict]) -> None:  # type: ignore[type-arg]
    frame, truth = d13
    # Copies beyond the first occurrence, comparing every feature and the label as text.
    dup = frame.astype(str).duplicated(keep="first")
    v10 = truth["expected"]["findings"]["V10"]
    assert int(dup.sum()) == 15 == v10["rows"]
    assert v10["count_convention"] == "extra_copies"  # 30 rows involved, 15 beyond the first


def test_non_firing_rules_hold_on_the_data(d13: tuple[pd.DataFrame, dict]) -> None:  # type: ignore[type-arg]
    frame, _ = d13
    labels = frame.label[frame.label != ""].str.strip().str.casefold()
    assert set(labels) == {"yes", "no"}  # V2: two values after trim and case-fold
    counts = labels.value_counts()
    assert counts.min() >= 30  # V3: no class below 30
    assert counts.min() / counts.sum() >= 0.05  # V11: minority not below 5%
    numeric = frame[FEATURES].apply(pd.to_numeric, errors="coerce")
    numeric = numeric.replace([float("inf"), float("-inf")], float("nan"))
    for method in ("pearson", "spearman"):
        corr = numeric.corr(method=method).abs().to_numpy()
        off = corr[~np.eye(len(FEATURES), dtype=bool)]
        assert float(np.nanmax(off)) < 0.95  # V12


def test_errors_and_infos_do_not_fire(d13: tuple[pd.DataFrame, dict]) -> None:  # type: ignore[type-arg]
    findings = d13[1]["expected"]["findings"]
    for rule in ("V2", "V3", "V11", "V12"):
        assert findings[rule]["fires"] is False
    assert set(findings) == {f"V{i}" for i in range(2, 13)}
    assert sorted(d13[1]["expected"]["warnings"]) == sorted(
        r for r, f in findings.items() if f["fires"]
    )


def test_defects_never_share_a_cell(d13: tuple[pd.DataFrame, dict]) -> None:  # type: ignore[type-arg]
    frame, _ = d13
    for col in FEATURES:
        for v in frame[col]:
            if isinstance(v, str):
                assert v in MISSING_TOKENS | {"inf", "-inf", "N/A"}
            else:
                assert isinstance(v, float)
