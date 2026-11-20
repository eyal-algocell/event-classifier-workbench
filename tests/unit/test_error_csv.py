"""M7-T03: error table CSV export (REQ-9.3-05)."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import numpy as np

from ecw.core.dataset import HandlingChoices, prepare
from ecw.core.errors import error_csv, error_table
from ecw.core.io import read_table
from ecw.core.mapping import Role, infer_mapping
from ecw.core.rules import ThresholdRule

SOURCE = """label,x,site
1,0.1,north
0,2.5,=HYPERLINK("http://example.invalid")
,9.9,unlabelled row is dropped
1,3.25,+south
0,-1.5,@east
1,7.123456789012345,-west
0,0.3333333333333333,plain
"""


def _load(tmp_path: Path) -> tuple[object, list[str], Path]:
    src = tmp_path / "events.csv"
    src.write_text(SOURCE, encoding="utf-8")
    t = read_table(src)
    m = infer_mapping(t).with_role("x", Role.FEATURE).with_role("site", Role.METADATA)
    ds = prepare(t, m, HandlingChoices())
    lines = src.read_text(encoding="utf-8").splitlines()
    site = [lines[int(r) - 1].split(",", 2)[2] for r in ds.row_ids]  # file line = row id
    return ds, site, src


def _rows(data: bytes) -> list[list[str]]:
    assert data.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM for Excel
    return list(csv.reader(io.StringIO(data[3:].decode("utf-8"))))


def test_row_ids_match_source(tmp_path: Path) -> None:
    ds, site, src = _load(tmp_path)
    t = error_table(
        ThresholdRule("upper", 1.0),
        ds.X,
        ds.y,
        ds.row_ids,
        list(ds.features),
        train_std=1.0,
        feature="x",
        metadata={"site": site},
    )
    rows = _rows(error_csv(t, "all"))
    header, body = rows[0], rows[1:]
    assert header == t.columns
    assert len(body) == len(t.tabs["all"]) == 6
    lines = src.read_text(encoding="utf-8").splitlines()
    ix, irow = header.index("x"), header.index("row_id")
    for r in body:
        source_line = lines[int(r[irow]) - 1].split(",")
        assert float(r[ix]) == float(source_line[1])  # same event as in the source file
    assert sorted(int(r[irow]) for r in body) == [2, 3, 5, 6, 7, 8]  # row 4 had no label


def test_floats_keep_full_precision(tmp_path: Path) -> None:
    ds, site, _ = _load(tmp_path)
    t = error_table(
        ThresholdRule("upper", 1.0),
        ds.X,
        ds.y,
        ds.row_ids,
        list(ds.features),
        train_std=1.0,
        feature="x",
    )
    body = _rows(error_csv(t, "all"))[1:]
    xs = {float(r[t.columns.index("x")]) for r in body}
    assert 7.123456789012345 in xs and 0.3333333333333333 in xs
    raw = error_csv(t, "all").decode("utf-8-sig")
    assert "7.123456789012345" in raw and "0.3333333333333333" in raw


def test_formula_injection_guard(tmp_path: Path) -> None:
    ds, site, _ = _load(tmp_path)
    t = error_table(
        ThresholdRule("upper", 1.0),
        ds.X,
        ds.y,
        ds.row_ids,
        list(ds.features),
        train_std=1.0,
        feature="x",
        metadata={"site": site},
    )
    body = _rows(error_csv(t, "all"))[1:]
    sites = {r[t.columns.index("site")] for r in body}
    assert '\'=HYPERLINK("http://example.invalid")' in sites
    assert {"'+south", "'@east", "'-west", "north", "plain"} <= sites
    xs = [r[t.columns.index("x")] for r in body]
    assert "-1.5" in xs  # numbers are not prefixed


def test_one_line_per_row_of_the_chosen_tab(tmp_path: Path) -> None:
    ds, site, _ = _load(tmp_path)
    t = error_table(
        ThresholdRule("upper", 1.0),
        ds.X,
        ds.y,
        ds.row_ids,
        list(ds.features),
        train_std=1.0,
        feature="x",
    )
    for tab in ("fp", "fn", "near", "all"):
        assert len(_rows(error_csv(t, tab))) == 1 + len(t.tabs[tab])


def test_missing_values_are_empty_cells() -> None:
    t = error_table(
        ThresholdRule("upper", 1.0),
        np.array([[np.nan], [2.0]]),
        np.array([1, 0], np.int8),
        np.array([2, 3]),
        ["x"],
        train_std=1.0,
        feature="x",
    )
    body = _rows(error_csv(t, "all"))[1:]
    r = next(r for r in body if r[0] == "2")
    assert r[t.columns.index("margin")] == "" and r[t.columns.index("x")] == ""
