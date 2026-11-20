"""M2-T15: D13 findings equal its truth file exactly, from CSV and XLSX (E1, D13)."""

from __future__ import annotations

from pathlib import Path

import pytest

from ecw.core.io import read_table
from ecw.core.mapping import infer_mapping
from ecw.core.validate import Severity, validate
from ecw.synth.truth import read_truth

DATA = Path(__file__).resolve().parents[3] / "ecw" / "synth" / "data"
TRUTH = read_truth(DATA / "D13.truth.json")["expected"]["findings"]


@pytest.fixture(scope="module", params=["D13.csv", "D13.xlsx"])
def report(request: pytest.FixtureRequest):  # type: ignore[no-untyped-def]
    t = read_table(DATA / request.param)
    m = infer_mapping(t)
    assert m.label == "label" and m.positive == "yes"
    return validate(t, m)


def test_d13_findings_equal_truth(report) -> None:  # type: ignore[no-untyped-def]
    fired = {f.rule for f in report.findings}
    expected = {r for r, f in TRUTH.items() if f["fires"]}
    assert fired == expected
    assert report.analysis_allowed
    assert all(f.severity == Severity.WARNING for f in report.findings)


def test_d13_counts(report) -> None:  # type: ignore[no-untyped-def]
    f = {x.rule: x for x in report.findings}
    assert f["V4"].rows == TRUTH["V4"]["rows"]
    assert f["V5"].details["counts"] == TRUTH["V5"]["columns"]
    assert f["V6"].details["counts"] == TRUTH["V6"]["columns"]
    assert f["V7"].details["counts"] == TRUTH["V7"]["columns"]
    assert f["V7"].details["sentinels"] == {c: TRUTH["V7"]["value"] for c in TRUTH["V7"]["columns"]}
    assert f["V8"].details["counts"] == TRUTH["V8"]["columns"]
    assert list(f["V9"].columns) == TRUTH["V9"]["columns"]
    assert f["V10"].rows == TRUTH["V10"]["rows"]
    assert f["V10"].details["count_convention"] == TRUTH["V10"]["count_convention"]
