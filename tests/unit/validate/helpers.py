"""Build small raw tables for validation tests."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ecw.core.io import RawTable, SourceInfo
from ecw.core.mapping import ColumnMapping, infer_mapping


def raw(columns: dict[str, list[str]]) -> RawTable:
    frame = pd.DataFrame(columns, dtype=str)
    return RawTable(
        tuple(columns),
        frame,
        np.arange(2, len(frame) + 2, dtype=np.int64),
        SourceInfo("t.csv", "0" * 64, 0),
    )


def table(labels: list[str], **features: list[str]) -> tuple[RawTable, ColumnMapping]:
    cols: dict[str, list[str]] = {"label": labels}
    if not features:
        rng = np.random.default_rng(0)
        features = {"x": [f"{v:.4f}" for v in rng.normal(size=len(labels))]}
    cols.update(features)
    t = raw(cols)
    return t, infer_mapping(t)


def balanced(n_pos: int, n_neg: int, pos: str = "1", neg: str = "0") -> list[str]:
    return [pos] * n_pos + [neg] * n_neg
