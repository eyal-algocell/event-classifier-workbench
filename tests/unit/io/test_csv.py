"""M2-T01: CSV/TSV reader (REQ-4-01, REQ-4-03, V1, E11)."""

from __future__ import annotations

from pathlib import Path

import pytest

from ecw.core.io import TableReadError, read_table

TABLE = [["id", "x", "label"], ["a", "1.5", "yes"], ["b", "-2.25", "no"], ["c", "3", "yes"]]


def write(tmp_path: Path, rows: list[list[str]], *, sep: str, encoding: str, newline: str) -> Path:
    text = newline.join(sep.join(r) for r in rows) + newline
    p = tmp_path / "t.csv"
    p.write_bytes(text.encode(encoding))
    return p


@pytest.mark.parametrize("sep", [",", ";", "\t", "|"])
@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252"])
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_delimiter_encoding_matrix(tmp_path: Path, sep: str, encoding: str, newline: str) -> None:
    t = read_table(write(tmp_path, TABLE, sep=sep, encoding=encoding, newline=newline))
    assert t.columns == ("id", "x", "label")
    assert t.rows() == [r for r in TABLE[1:]]
    assert t.delimiter == sep


def test_non_ascii_cp1252(tmp_path: Path) -> None:
    rows = [["name", "x"], ["Zürich", "1"], ["Ålesund", "2"]]
    t = read_table(write(tmp_path, rows, sep=",", encoding="cp1252", newline="\n"))
    assert t.encoding == "cp1252"
    assert t.column("name") == ["Zürich", "Ålesund"]


def test_decimal_comma(tmp_path: Path) -> None:
    rows = [["x", "y", "label"], ["1,5", "2,25", "1"], ["-0,75", "3", "0"]]
    t = read_table(write(tmp_path, rows, sep=";", encoding="utf-8", newline="\n"))
    assert t.column("x") == ["1.5", "-0.75"]
    assert t.column("y") == ["2.25", "3"]
    assert any(n.code == "decimal_comma" and "x" in n.detail for n in t.notes)


def test_ambiguous_decimal_is_clear_error(tmp_path: Path) -> None:
    rows = [["speed", "label"], ["1,5", "1"], ["2.5", "0"]]
    with pytest.raises(TableReadError) as e:
        read_table(write(tmp_path, rows, sep=";", encoding="utf-8", newline="\n"))
    assert "speed" in str(e.value) and "decimal" in str(e.value)


def test_header_only_or_one_column_is_V1_error(tmp_path: Path) -> None:
    with pytest.raises(TableReadError) as e:
        read_table(write(tmp_path, [["a", "b"]], sep=",", encoding="utf-8", newline="\n"))
    assert e.value.rule == "V1"
    with pytest.raises(TableReadError) as e:
        read_table(write(tmp_path, [["a"], ["1"], ["2"]], sep=",", encoding="utf-8", newline="\n"))
    assert e.value.rule == "V1" and "2 columns" in str(e.value)


def test_empty_file_is_V1_error(tmp_path: Path) -> None:
    p = tmp_path / "empty.csv"
    p.write_bytes(b"")
    with pytest.raises(TableReadError) as e:
        read_table(p)
    assert e.value.rule == "V1"


def test_duplicate_and_blank_headers_renamed(tmp_path: Path) -> None:
    rows = [["a", "a", "", " "], ["1", "2", "3", "4"], ["5", "6", "7", "8"]]
    t = read_table(write(tmp_path, rows, sep=",", encoding="utf-8", newline="\n"))
    assert t.columns == ("a", "a_2", "column_3", "column_4")
    note = next(n for n in t.notes if n.code == "renamed_columns")
    assert "a_2" in note.detail and "column_3" in note.detail


def test_row_ids_are_file_row_numbers(tmp_path: Path) -> None:
    t = read_table(write(tmp_path, TABLE, sep=",", encoding="utf-8", newline="\n"))
    assert list(t.row_ids) == [2, 3, 4]


def test_quoted_fields_keep_delimiters(tmp_path: Path) -> None:
    p = tmp_path / "q.csv"
    p.write_text('name,x\n"Smith, J",1\n"a ""b""",2\n', encoding="utf-8")
    t = read_table(p)
    assert t.column("name") == ["Smith, J", 'a "b"']


def test_cells_are_raw_strings(tmp_path: Path) -> None:
    p = tmp_path / "raw.csv"
    p.write_text("x,y\nNaN,\nnull,007\n", encoding="utf-8")
    t = read_table(p)
    assert t.column("x") == ["NaN", "null"] and t.column("y") == ["", "007"]


def test_ragged_row_is_clear_error(tmp_path: Path) -> None:
    p = tmp_path / "rag.csv"
    p.write_text("a,b\n1,2\n3,4,5\n", encoding="utf-8")
    with pytest.raises(TableReadError) as e:
        read_table(p)
    assert "row 3" in str(e.value)


def test_source_info(tmp_path: Path) -> None:
    import hashlib

    p = write(tmp_path, TABLE, sep=",", encoding="utf-8", newline="\n")
    t = read_table(p)
    assert t.source.name == "t.csv"
    assert t.source.sha256 == hashlib.sha256(p.read_bytes()).hexdigest()
    assert t.source.size_bytes == p.stat().st_size


def test_tsv_extension_reads_tabs(tmp_path: Path) -> None:
    p = tmp_path / "t.tsv"
    p.write_text("a\tb\n1\t2\n", encoding="utf-8")
    assert read_table(p).delimiter == "\t"
