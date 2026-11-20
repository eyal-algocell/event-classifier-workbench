"""Shared data for model tests: shipped synthetic sets as arrays with a fixed split."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from ecw.synth import generate


def xy(
    dataset_id: str, n: int | None = None, seed: int = 20261120
) -> tuple[NDArray[np.float64], NDArray[np.int8], list[str]]:
    ds = generate(dataset_id, n=n, seed=seed) if n else generate(dataset_id, seed=seed)
    names = [c for c in ds.frame.columns if c != "label"]
    return (
        ds.frame[names].to_numpy(dtype=np.float64),
        ds.frame["label"].to_numpy(dtype=np.int8),
        names,
    )


def train_mask(n: int, share: float = 0.6, seed: int = 0) -> NDArray[np.bool_]:
    rng = np.random.default_rng(seed)
    return rng.random(n) < share
