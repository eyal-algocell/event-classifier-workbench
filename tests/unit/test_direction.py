"""M3-T09: direction detection and lock (REQ-5.1-05..07, S6 single seed)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from ecw.core.direction import resolve_direction
from tests.helpers.datasets import shipped_arrays


def test_d03_lower() -> None:
    feats, y, truth = shipped_arrays("D03")
    r = resolve_direction(feats["f1"], y)
    assert r.direction == "lower" and r.auto
    assert r.badge == "direction: lower is positive"
    se = math.sqrt(0.856 * 0.144 / 1500)  # generous: 3 x a binomial-scale SE
    assert abs(r.corrected_auc - truth["features"]["f1"]["auc"]) <= 3 * 2 * se
    assert r.corrected_auc_label == "direction-corrected"


def test_d02_upper() -> None:
    feats, y, _ = shipped_arrays("D02")
    r = resolve_direction(feats["f_d20"], y)
    assert r.direction == "upper" and r.badge is None


def test_auc_exactly_half_is_upper() -> None:
    x = np.ones(10)
    y = np.array([0, 1] * 5, dtype=np.int8)
    r = resolve_direction(x, y)
    assert r.direction == "upper" and r.corrected_auc == 0.5


def test_lock() -> None:
    feats, y, _ = shipped_arrays("D03")
    r = resolve_direction(feats["f1"], y, lock="upper")
    assert r.direction == "upper" and not r.auto
    assert r.auc_upper < 0.5
    assert r.corrected_auc == pytest.approx(max(r.auc_upper, 1 - r.auc_upper))
    lower = resolve_direction(feats["f1"], y, lock="lower")
    assert lower.direction == "lower" and lower.badge == "direction: lower is positive"


def test_bad_lock() -> None:
    with pytest.raises(ValueError, match="lock"):
        resolve_direction(np.array([1.0, 2.0]), np.array([0, 1], dtype=np.int8), lock="up")  # type: ignore[arg-type]
