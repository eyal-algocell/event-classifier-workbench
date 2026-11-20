"""Shared checks for synthetic dataset tests: sample statistics within 4 standard errors."""

from __future__ import annotations

import numpy as np
import pandas as pd


def mean_ok(x: np.ndarray, mu: float, sd: float) -> bool:
    return abs(float(np.mean(x)) - mu) <= 4 * sd / np.sqrt(len(x))


def sd_ok(x: np.ndarray, sd: float) -> bool:
    # SE of the sample SD for Gaussian data is about sd / sqrt(2(n-1)).
    return abs(float(np.std(x, ddof=1)) - sd) <= 4 * sd / np.sqrt(2 * (len(x) - 1))


def prop_ok(k: int, n: int, p: float) -> bool:
    return abs(k / n - p) <= 4 * np.sqrt(p * (1 - p) / n)


def by_class(frame: pd.DataFrame, col: str) -> tuple[np.ndarray, np.ndarray]:
    return (
        frame.loc[frame["label"] == 1, col].to_numpy(),
        frame.loc[frame["label"] == 0, col].to_numpy(),
    )
