"""M3-T01: threshold grid and confusion curve (REQ-5.2-01, E8, E9)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from ecw.core.roc import confusion_curve, threshold_grid


def test_midpoints() -> None:
    assert threshold_grid(np.array([1.0, 2.0, 2.0, 5.0])).tolist() == [
        -math.inf,
        1.5,
        3.5,
        math.inf,
    ]


def test_e9_two_unique() -> None:
    g = threshold_grid(np.array([3.0, 7.0, 3.0]))
    assert g.tolist() == [-math.inf, 5.0, math.inf]
    assert np.isfinite(g).sum() == 1


def test_e8_extreme_values() -> None:
    with np.errstate(all="raise"):
        g = threshold_grid(np.array([-1e300, 1e300]))
        assert g.tolist() == [-math.inf, 0.0, math.inf]
        g = threshold_grid(np.array([1.7976931348623157e308, 1.0e308]))
        assert np.isfinite(g[1])


def test_adjacent_floats_are_separated() -> None:
    a = 1.0
    b = float(np.nextafter(a, 2.0))
    x = np.array([a, b])
    y = np.array([0, 1], dtype=np.int8)
    c = confusion_curve(x, y, "upper")
    # Some threshold must put b positive and a negative.
    assert any(tp == 1 and fp == 0 for tp, fp in zip(c.tp, c.fp, strict=True))
    lower = confusion_curve(x, 1 - y, "lower")
    assert any(tp == 1 and fp == 0 for tp, fp in zip(lower.tp, lower.fp, strict=True))


def test_negative_zero_is_one_value() -> None:
    assert threshold_grid(np.array([-0.0, 0.0, 1.0])).tolist() == [-math.inf, 0.5, math.inf]


def test_subnormals_separated() -> None:
    x = np.array([5e-324, 1e-323])
    c = confusion_curve(x, np.array([0, 1], dtype=np.int8), "upper")
    assert c.thresholds[1] == 1e-323 or 5e-324 < c.thresholds[1] < 1e-323
    assert (c.tp[1], c.fp[1]) == (1, 0)


def test_curve_counts_upper() -> None:
    x = np.array([1.0, 2.0, 2.0, 5.0])
    y = np.array([0, 0, 1, 1], dtype=np.int8)
    c = confusion_curve(x, y, "upper")
    assert c.thresholds.tolist() == [math.inf, 3.5, 1.5, -math.inf]
    assert c.tp.tolist() == [0, 1, 2, 2]
    assert c.fp.tolist() == [0, 0, 1, 2]
    assert (c.P, c.N, c.direction) == (2, 2, "upper")


def test_curve_counts_lower() -> None:
    x = np.array([1.0, 2.0, 2.0, 5.0])
    y = np.array([1, 1, 0, 0], dtype=np.int8)
    c = confusion_curve(x, y, "lower")
    assert c.thresholds.tolist() == [-math.inf, 1.5, 3.5, math.inf]
    assert c.tp.tolist() == [0, 1, 2, 2]
    assert c.fp.tolist() == [0, 0, 1, 2]


def test_rejects_nan_and_bad_labels() -> None:
    with pytest.raises(ValueError, match="missing"):
        confusion_curve(np.array([1.0, np.nan]), np.array([0, 1], dtype=np.int8), "upper")
    with pytest.raises(ValueError, match="both classes"):
        confusion_curve(np.array([1.0, 2.0]), np.array([1, 1], dtype=np.int8), "upper")
