"""M2-T03: file limits (REQ-15-07, E12)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from ecw.core.io import MAX_BYTES, MAX_COLS, MAX_ROWS, Limits, TableReadError, read_table


def test_spec_limits() -> None:
    assert (MAX_BYTES, MAX_ROWS, MAX_COLS) == (200 * 2**20, 1_000_000, 500)


def test_size_over_200mb_refused(tmp_path: Path) -> None:
    p = tmp_path / "huge.csv"
    with p.open("wb") as fh:
        fh.write(b"a,b\n1,2\n")
        fh.seek(MAX_BYTES + 2**20)
        fh.write(b"\n")
    with pytest.raises(TableReadError) as e:
        read_table(p)
    msg = str(e.value)
    assert "200 MB" in msg and "201" in msg
    assert e.value.rule == "limit"


def test_rows_over_limit_refused(tmp_path: Path) -> None:
    p = tmp_path / "rows.csv"
    p.write_text("a,b\n" + "1,2\n" * 11, encoding="utf-8")
    with pytest.raises(TableReadError) as e:
        read_table(p, limits=Limits(max_rows=10))
    assert "11" in str(e.value) and "10" in str(e.value)
    assert read_table(p, limits=Limits(max_rows=11)).n_rows == 11


def test_columns_over_limit_refused(tmp_path: Path) -> None:
    p = tmp_path / "cols.csv"
    p.write_text(",".join(f"c{i}" for i in range(6)) + "\n" + ",".join("1" * 6) + "\n", "utf-8")
    with pytest.raises(TableReadError) as e:
        read_table(p, limits=Limits(max_cols=5))
    assert "6 columns" in str(e.value)


def test_excel_size_limit(tmp_path: Path) -> None:
    p = tmp_path / "big.xlsx"
    with p.open("wb") as fh:
        fh.seek(MAX_BYTES + 1)
        fh.write(b"\0")
    with pytest.raises(TableReadError, match="200 MB"):
        read_table(p)


@pytest.mark.slow
def test_50mb_accepted(tmp_path: Path) -> None:
    rng = np.random.default_rng(1)
    p = tmp_path / "fifty.csv"
    cols = 40
    with p.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(",".join(f"f{i}" for i in range(cols)) + ",label\n")
        while fh.tell() < 50 * 2**20:
            block = rng.normal(size=(5000, cols))
            labels = rng.integers(0, 2, 5000)
            for row, lab in zip(block, labels, strict=True):
                fh.write(",".join(f"{v:.6f}" for v in row) + f",{lab}\n")
    t = read_table(p)
    assert t.n_rows > 100_000 and len(t.columns) == cols + 1
