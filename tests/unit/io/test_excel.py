"""M2-T02: Excel reader (REQ-4-02, E10)."""

from __future__ import annotations

from pathlib import Path

import pytest

from ecw.core.io import SheetChoiceRequired, TableReadError, list_sheets, read_table
from tests.fixtures import make_excel

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "excel"


def test_list_sheets(tmp_path: Path) -> None:
    p = make_excel.three_sheets(tmp_path / "three.xlsx")
    assert list_sheets(p) == ["events", "notes", "meta"]
    with pytest.raises(SheetChoiceRequired) as e:
        read_table(p)
    assert e.value.sheets == ["events", "notes", "meta"]


def test_read_chosen_sheet(tmp_path: Path) -> None:
    p = make_excel.three_sheets(tmp_path / "three.xlsx")
    t = read_table(p, sheet="events")
    assert t.columns == ("x", "label") and t.sheet == "events"
    assert t.rows() == [["1.5", "yes"], ["2", "no"]]  # Excel stores 2.0 as the integer 2
    assert list(t.row_ids) == [2, 3]


def test_unknown_sheet_is_clear_error(tmp_path: Path) -> None:
    p = make_excel.three_sheets(tmp_path / "three.xlsx")
    with pytest.raises(TableReadError, match="nope"):
        read_table(p, sheet="nope")


def test_single_sheet_needs_no_choice(tmp_path: Path) -> None:
    p = make_excel.formulas(tmp_path / "f.xlsx", cache=True)
    assert read_table(p).n_rows == 2


def test_formula_cached_values_read(tmp_path: Path) -> None:
    t = read_table(make_excel.formulas(tmp_path / "f.xlsx", cache=True))
    assert t.column("b") == ["6", "8"]


def test_formula_without_cached_value_is_clear_error(tmp_path: Path) -> None:
    with pytest.raises(TableReadError) as e:
        read_table(make_excel.formulas(tmp_path / "f.xlsx", cache=False))
    assert "formula" in str(e.value) and "B2" in str(e.value)
    assert "Excel" in e.value.action


def test_merged_header_flagged(tmp_path: Path) -> None:
    t = read_table(make_excel.merged_header(tmp_path / "m.xlsx"))
    assert t.columns == ("speed", "column_2", "label")
    note = next(n for n in t.notes if n.code == "merged_header")
    assert "A1:B1" in note.detail


def test_xls_read() -> None:
    t = read_table(FIXTURES / "simple.xls")
    assert t.columns == ("x", "label")
    assert t.column("x") == ["1.5", "2.0", "-0.25"]
    assert t.column("label") == ["yes", "no", "yes"]


def test_excel_booleans_and_empty_cells(tmp_path: Path) -> None:
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["flag", "x"])
    ws.append([True, None])
    ws.append([False, 2])
    p = make_excel.save(wb, tmp_path / "b.xlsx")
    t = read_table(p)
    assert t.column("flag") == ["TRUE", "FALSE"]
    assert t.column("x") == ["", "2"]


def test_corrupt_xlsx_is_clear_error(tmp_path: Path) -> None:
    p = tmp_path / "bad.xlsx"
    p.write_bytes(b"not a zip")
    with pytest.raises(TableReadError, match="Excel"):
        read_table(p)
