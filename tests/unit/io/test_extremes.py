"""M2-T15: extreme values survive reading and profiling (E8)."""

from __future__ import annotations

import math
import struct
from pathlib import Path

import numpy as np

from ecw.core.dataset import HandlingChoices, prepare
from ecw.core.io import read_table
from ecw.core.mapping import infer_mapping
from ecw.core.profile import feature_table

VALUES = [1e300, -1e300, -0.0, 5e-324, 1.7976931348623157e308, -2.2250738585072014e-308]


def _bits(v: float) -> bytes:
    return struct.pack("<d", v)


def test_extreme_values_survive(tmp_path: Path) -> None:
    p = tmp_path / "x.csv"
    rows = ["x,label"] + [f"{v!r},{i % 2}" for i, v in enumerate(VALUES * 10)]
    p.write_text("\n".join(rows) + "\n", encoding="utf-8")
    t = read_table(p)
    m = infer_mapping(t)
    ds = prepare(t, m, HandlingChoices())
    x = ds.feature("x").values
    assert [_bits(v) for v in x[: len(VALUES)]] == [_bits(v) for v in VALUES]
    row = feature_table(ds, set())[0]
    for key in ("min", "max", "mean", "median", "std"):
        assert row[key] is not None and math.isfinite(row[key]), key
    assert row["max"] == VALUES[4] and row["min"] == -1e300
    present = np.array(VALUES * 10)
    scale = np.abs(present).max()
    assert math.isclose(row["std"], float((present / scale).std(ddof=1) * scale), rel_tol=1e-12)


def test_median_of_two_huge_values_does_not_overflow(tmp_path: Path) -> None:
    p = tmp_path / "m.csv"
    big = 1.7976931348623157e308
    p.write_text("x,label\n" + "".join(f"{big!r},{i % 2}\n" for i in range(40)), encoding="utf-8")
    t = read_table(p)
    ds = prepare(t, infer_mapping(t).with_role("x", infer_mapping(t).roles["x"]), HandlingChoices())
    row = feature_table(ds, set())[0]
    assert row["median"] == big and row["mean"] == big
