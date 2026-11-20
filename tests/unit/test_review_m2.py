"""M2 review fixes: each test reproduces one finding."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import openpyxl
import pytest

from ecw.core.dataset import HandlingChoices, prepare
from ecw.core.io import TableReadError, read_table
from ecw.core.mapping import infer_mapping
from ecw.core.profile import box_stats, distribution
from ecw.core.validate import Severity, detect_sentinels, validate
from tests.fixtures import make_excel
from tests.unit.validate.helpers import table

# --- Finding 4: profile distribution at E8 magnitudes ----------------------------------


@pytest.mark.parametrize(
    "values",
    [
        [-1e300, 1e300] + [0.0] * 38,
        [5e-324 * k for k in range(40)],
        [1.7976931348623157e308, -1.7976931348623157e308] * 20,
    ],
    ids=["1e300", "subnormal", "max-double"],
)
def test_distribution_at_extremes_never_raises(values: list[float]) -> None:
    t, m = table(["1", "0"] * 20, x=[repr(v) for v in values])
    with np.errstate(over="raise", invalid="raise"):
        d = distribution(prepare(t, m, HandlingChoices()), "x")
    assert all(np.isfinite(d["edges"]))
    assert sum(d["pos_counts"]) + sum(d["neg_counts"]) == 40
    for side in ("pos_box", "neg_box"):
        assert all(np.isfinite(v) for v in d[side].values())  # type: ignore[union-attr]


def test_box_stats_median_of_opposite_max_doubles() -> None:
    big = 1.7976931348623157e308
    b = box_stats(np.array([big, -big, big, -big]))
    assert b is not None and b["median"] == 0.0 and np.isfinite(b["q1"])


# --- Finding 5: Excel row IDs are sheet row numbers ------------------------------------


def test_excel_row_ids_keep_sheet_numbers(tmp_path: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append([])  # sheet row 1 empty
    ws.append(["x", "label"])  # header on row 2
    ws.append([1.0, 1])  # row 3
    ws.append([])  # row 4 empty
    ws.append([2.0, 0])  # row 5
    t = read_table(make_excel.save(wb, tmp_path / "gaps.xlsx"))
    assert t.columns == ("x", "label")
    assert list(t.row_ids) == [3, 5]


# --- Finding 6: corrupt .xls ------------------------------------------------------------


def test_truncated_xls_is_clear_error(tmp_path: Path) -> None:
    src = Path(__file__).resolve().parents[1] / "fixtures" / "excel" / "simple.xls"
    p = tmp_path / "cut.xls"
    p.write_bytes(src.read_bytes()[:1500])
    with pytest.raises(TableReadError, match="Excel"):
        read_table(p)


# --- Finding 7: UTF-16 ------------------------------------------------------------------


@pytest.mark.parametrize("encoding", ["utf-16", "utf-16-be"])
def test_utf16_files_are_decoded(tmp_path: Path, encoding: str) -> None:
    text = "x\tlabel\n1.5\tyes\n2.5\tno\n"
    p = tmp_path / "u.txt"
    bom = b"\xff\xfe" if encoding == "utf-16" else b"\xfe\xff"
    body = text.encode("utf-16-le" if encoding == "utf-16" else "utf-16-be")
    p.write_bytes(bom + body)
    t = read_table(p)
    assert t.columns == ("x", "label") and t.column("label") == ["yes", "no"]


def test_nul_bytes_without_bom_are_refused(tmp_path: Path) -> None:
    p = tmp_path / "n.csv"
    p.write_bytes("x,label\n1,1\n".encode("utf-16-le"))
    with pytest.raises(TableReadError, match="UTF-16|NUL"):
        read_table(p)


# --- Finding 8: positive value in raw case ----------------------------------------------


def test_with_label_case_folds_values() -> None:
    t, m = table(["Yes", "No"] * 20)
    m2 = m.with_label("label", {"Yes", "No"})
    assert m2.positive == "yes"
    assert prepare(t, m2, HandlingChoices()).n_pos == 20


def test_positive_not_among_labels_is_an_error() -> None:
    from dataclasses import replace

    t, m = table(["yes", "no"] * 20)
    broken = replace(m, positive="Yes!")
    report = validate(t, broken)
    assert any(f.rule == "mapping" and "positive" in f.message for f in report.errors)


# --- Finding 9: fingerprint covers sheet and sentinels ----------------------------------


def test_fingerprint_depends_on_sheet(tmp_path: Path) -> None:
    wb = openpyxl.Workbook()
    a = wb.active
    assert a is not None
    a.title = "a"
    b = wb.create_sheet("b")
    for ws in (a, b):
        ws.append(["x", "label"])
        for i in range(40):
            ws.append([float(i), i % 2])
    p = make_excel.save(wb, tmp_path / "two.xlsx")
    ta, tb = read_table(p, sheet="a"), read_table(p, sheet="b")
    m = infer_mapping(ta)
    assert (
        prepare(ta, m, HandlingChoices()).fingerprint
        != prepare(tb, m, HandlingChoices()).fingerprint
    )


def test_fingerprint_depends_on_sentinels() -> None:
    x = [f"{v:.4f}" for v in np.random.default_rng(1).normal(size=200)]
    for i in range(0, 200, 10):
        x[i] = "-999"
    t, m = table(["1", "0"] * 100, x=x)
    c = HandlingChoices(sentinel_is_missing={"x": True})
    with_s = prepare(t, m, c, detect_sentinels(t, m)).fingerprint
    without = prepare(t, m, c, {}).fingerprint
    assert with_s != without


# --- Minor re-graded Important: validate must not raise on a stale mapping --------------


def test_stale_mapping_column_is_a_finding_not_an_exception() -> None:
    from dataclasses import replace

    from ecw.core.mapping import Role

    t, m = table(["1", "0"] * 20)
    stale = replace(m, roles={**m.roles, "gone": Role.FEATURE})
    report = validate(t, stale)
    assert any(f.rule == "mapping" and "gone" in f.message for f in report.errors)
    assert all(f.severity in Severity for f in report.findings)
