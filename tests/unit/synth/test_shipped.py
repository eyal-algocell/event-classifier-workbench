"""M1-T12: CSV/XLSX export and the shipped dataset copies (REQ-12.1-02)."""

from __future__ import annotations

import csv
import io
import subprocess
import sys
import time
from pathlib import Path

import openpyxl
import pytest

from ecw.synth import DEFAULT_SEED, generate
from ecw.synth.export import csv_bytes, write_xlsx
from ecw.synth.truth import dumps_truth, read_truth

DATA = Path(__file__).resolve().parents[3] / "ecw" / "synth" / "data"
SHIPPED = [
    "D01",
    "D02",
    "D03",
    "D04",
    "D05",
    "D06",
    "D07",
    "D08",
    "D09",
    "D10",
    "D11",
    "D12",
    "D13",
    "D16",
    "D17",
]


def test_shipped_set() -> None:
    for i in SHIPPED:
        for suffix in (".csv", ".xlsx", ".truth.json"):
            assert (DATA / f"{i}{suffix}").is_file(), f"{i}{suffix}"
    assert (DATA / "D18.truth.json").is_file()
    assert not (DATA / "D18.csv").exists() and not (DATA / "D18.xlsx").exists()


@pytest.mark.parametrize("dataset_id", SHIPPED)
def test_shipped_csv_reproducible(dataset_id: str) -> None:
    ds = generate(dataset_id, seed=DEFAULT_SEED)
    assert (DATA / f"{dataset_id}.csv").read_bytes() == csv_bytes(ds)
    shipped = read_truth(DATA / f"{dataset_id}.truth.json")
    # Tolerances are added by scripts/calibrate_tolerances.py; everything else regenerates.
    ds.truth["tolerances"] = shipped["tolerances"]
    assert dumps_truth(shipped) == dumps_truth(ds.truth)


def test_d18_truth_reproducible() -> None:
    truth = generate("D18").truth
    shipped = read_truth(DATA / "D18.truth.json")
    truth["tolerances"] = shipped["tolerances"]
    assert dumps_truth(shipped) == dumps_truth(truth)


def _csv_rows(dataset_id: str) -> list[list[str]]:
    text = (DATA / f"{dataset_id}.csv").read_text(encoding="utf-8")
    return list(csv.reader(io.StringIO(text)))


def _cell_text(v: object) -> str:
    return "" if v is None else str(v)


def _members(path: Path) -> dict[str, bytes]:
    # Compare unzipped content: deflate output can differ between zlib builds (zlib-ng),
    # so archive bytes are not a portable reproducibility check.
    import zipfile

    with zipfile.ZipFile(path) as z:
        return {n: z.read(n) for n in z.namelist()}


def test_shipped_xlsx_reproducible(tmp_path: Path) -> None:
    write_xlsx(generate("D03"), tmp_path / "D03.xlsx")
    assert _members(tmp_path / "D03.xlsx") == _members(DATA / "D03.xlsx")


@pytest.mark.parametrize("dataset_id", ["D01", "D09", "D12", "D13", "D17"])
def test_xlsx_matches_csv(dataset_id: str) -> None:
    rows = _csv_rows(dataset_id)
    wb = openpyxl.load_workbook(DATA / f"{dataset_id}.xlsx", read_only=True)
    try:
        ws = wb.active
        assert ws is not None
        xl_rows = list(ws.iter_rows(values_only=True))
    finally:
        wb.close()
    assert len(xl_rows) == len(rows)
    for csv_row, xl_row in zip(rows, xl_rows, strict=True):
        # Read-only mode drops trailing empty cells (D13's missing labels).
        padded = list(xl_row) + [None] * (len(csv_row) - len(xl_row))
        for a, b in zip(csv_row, padded, strict=True):
            if isinstance(b, int | float) and not isinstance(b, bool):
                assert float(a) == float(b)
            else:
                assert a == _cell_text(b)


def test_csv_format() -> None:
    raw = (DATA / "D01.csv").read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf") and b"\r\n" not in raw
    header, first = raw.decode().splitlines()[:2]
    assert header == "f1,f2,label"
    assert all(len(v.split(".")[-1]) <= 6 for v in first.split(",")[:2])


def test_missing_values_are_empty_cells() -> None:
    rows = _csv_rows("D17")
    empty = sum(v == "" for r in rows[1:] for v in r[:-1])
    assert empty == round(0.02 * 8000)  # 2% of rows, one missing cell each


def test_xlsx_is_deterministic(tmp_path: Path) -> None:
    ds = generate("D03")
    write_xlsx(ds, tmp_path / "a.xlsx")
    time.sleep(1.1)  # cross a second boundary: openpyxl stamps save time to the second
    write_xlsx(ds, tmp_path / "b.xlsx")
    assert _members(tmp_path / "a.xlsx") == _members(tmp_path / "b.xlsx")


@pytest.mark.slow
def test_cli_synth_d18(tmp_path: Path) -> None:
    subprocess.run(
        [sys.executable, "-m", "ecw", "synth", "D18", "--out", str(tmp_path)], check=True
    )
    with (tmp_path / "D18.csv").open(encoding="utf-8") as fh:
        assert sum(1 for _ in fh) == 100_001
    assert (tmp_path / "D18.truth.json").is_file()


def test_cli_synth_small(tmp_path: Path) -> None:
    subprocess.run(
        [sys.executable, "-m", "ecw", "synth", "D01", "--out", str(tmp_path), "--format", "both"],
        check=True,
    )
    assert (tmp_path / "D01.csv").read_bytes() == (DATA / "D01.csv").read_bytes()
    assert (tmp_path / "D01.xlsx").is_file() and (tmp_path / "D01.truth.json").is_file()
