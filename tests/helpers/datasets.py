"""Shared data for engine tests (plan M3 preamble)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from hypothesis import strategies as st
from numpy.typing import NDArray

from ecw.synth.truth import read_truth

DATA = Path(__file__).resolve().parents[2] / "ecw" / "synth" / "data"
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


def shipped_arrays(
    dataset_id: str,
) -> tuple[dict[str, NDArray[np.float64]], NDArray[np.int8], dict[str, Any]]:
    """Feature arrays (missing rows kept as NaN), labels and truth for a numeric shipped set."""
    import pandas as pd

    frame = pd.read_csv(DATA / f"{dataset_id}.csv")
    y = frame.pop("label").to_numpy(dtype=np.int8)
    feats = {c: frame[c].to_numpy(dtype=np.float64) for c in frame.columns}
    return feats, y, read_truth(DATA / f"{dataset_id}.truth.json")


def random_binary(n: int, *, ties: bool, seed: int) -> tuple[NDArray[np.float64], NDArray[np.int8]]:
    rng = np.random.default_rng(seed)
    y = rng.integers(0, 2, n).astype(np.int8)
    y[0], y[1] = 0, 1  # both classes present
    if ties:
        x = rng.integers(0, max(2, n // 5), n).astype(np.float64) + y * rng.integers(0, 2, n)
    else:
        x = rng.normal(size=n) + 0.8 * y
    return x, y


@st.composite
def labeled_feature(
    draw: st.DrawFn, min_size: int = 2, max_size: int = 200
) -> tuple[NDArray[np.float64], NDArray[np.int8]]:
    """(x, y) with both classes present; values mix small integers (ties) and floats."""
    n = draw(st.integers(min_size, max_size))
    y = np.array(draw(st.lists(st.integers(0, 1), min_size=n, max_size=n)), dtype=np.int8)
    y[0], y[-1] = 0, 1
    values = st.one_of(
        st.integers(-5, 5).map(float),
        st.floats(-1e6, 1e6, allow_nan=False, allow_infinity=False),
    )
    x = np.array(draw(st.lists(values, min_size=n, max_size=n)), dtype=np.float64)
    return x, y
