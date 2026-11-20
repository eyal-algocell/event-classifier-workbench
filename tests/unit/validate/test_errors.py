"""M2-T06: validation framework, V1–V3 (REQ-4-12, V1, V2, V3, E2, E3, E7)."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from ecw.core.io import TableReadError
from ecw.core.mapping import Role
from ecw.core.validate import Finding, Severity, finding_from_read_error, validate
from tests.unit.validate.helpers import balanced, raw, table


def rules(report: object) -> dict[str, Finding]:
    return {f.rule: f for f in report.findings}  # type: ignore[attr-defined]


def test_finding_model() -> None:
    t, m = table(balanced(40, 40))
    report = validate(t, m)
    assert report.analysis_allowed
    f = Finding("V3", Severity.WARNING, "msg", rows=3, columns=("x",), details={"k": 1})
    assert (f.rule, f.severity, f.rows, f.columns) == ("V3", "warning", 3, ("x",))


def test_v1_from_reader_error() -> None:
    f = finding_from_read_error(TableReadError("The file is empty."))
    assert f.rule == "V1" and f.severity == Severity.ERROR and "empty" in f.message


def test_v2_trim_and_casefold_passes() -> None:
    labels = [" Yes", "yes", "NO", "no "] * 10
    t, m = table(labels)
    assert "V2" not in rules(validate(t, m))


def test_v2_three_values_lists_counts() -> None:
    labels = ["a"] * 12 + ["b"] * 11 + ["c"] * 10
    t, m = table(labels)
    m = m.with_role("label", Role.LABEL) if m.label is None else m
    report = validate(t, m)
    v2 = rules(report)["V2"]
    assert v2.severity == Severity.ERROR
    assert v2.details["values"] == {"a": 12, "b": 11, "c": 10}
    assert "a (12)" in v2.message and "c (10)" in v2.message
    assert not report.analysis_allowed


def test_e2_one_class() -> None:
    t, m = table(["1"] * 40)
    m = m.with_role("label", Role.LABEL)
    report = validate(t, m)
    assert rules(report)["V2"].severity == Severity.ERROR
    assert not report.analysis_allowed


def test_v3_boundaries() -> None:
    cases = {9: Severity.ERROR, 10: Severity.WARNING, 29: Severity.WARNING, 30: None}
    for n_min, expected in cases.items():
        t, m = table(balanced(n_min, 50))
        v3 = rules(validate(t, m)).get("V3")
        if expected is None:
            assert v3 is None, n_min
        else:
            assert v3 is not None and v3.severity == expected, n_min
            assert v3.details["counts"] == {"1": n_min, "0": 50}


def test_e7_tiny_n_never_raises() -> None:
    t, m = table(balanced(2, 2))
    report = validate(t, m)
    assert rules(report)["V3"].severity == Severity.ERROR
    assert not report.analysis_allowed


def test_no_label_is_an_error() -> None:
    t = raw({"x": ["1", "2", "3"], "y": ["4", "5", "6"]})
    from ecw.core.mapping import infer_mapping

    report = validate(t, infer_mapping(t))
    assert any(f.rule == "mapping" and "label" in f.message for f in report.errors)
    assert not report.analysis_allowed


def test_no_feature_is_an_error() -> None:
    t = raw({"label": ["1", "0"] * 20, "name": ["a", "b"] * 20})
    from ecw.core.mapping import infer_mapping

    report = validate(t, infer_mapping(t))
    assert any(f.rule == "mapping" and "feature" in f.message for f in report.errors)


cells = st.text(alphabet=st.characters(codec="utf-8", exclude_categories=["Cs"]), max_size=6)


@given(
    st.integers(0, 50).flatmap(
        lambda n: st.tuples(
            st.lists(cells, min_size=n, max_size=n), st.lists(cells, min_size=n, max_size=n)
        )
    )
)
def test_validate_never_raises(cols: tuple[list[str], list[str]]) -> None:
    from ecw.core.mapping import infer_mapping

    t = raw({"a": cols[0], "b": cols[1]})
    report = validate(t, infer_mapping(t))
    assert isinstance(report.analysis_allowed, bool)
