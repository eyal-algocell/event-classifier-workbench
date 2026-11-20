"""M3-T01: P5 and P6 (spec §14.3)."""

from __future__ import annotations

import numpy as np
from hypothesis import given

from ecw.core.roc import confusion_curve
from tests.helpers.datasets import labeled_feature


@given(labeled_feature())
def test_p5_counts_sum(data: tuple[np.ndarray, np.ndarray]) -> None:
    x, y = data
    for direction in ("upper", "lower"):
        c = confusion_curve(x, y, direction)
        fn, tn = c.P - c.tp, c.N - c.fp
        assert np.all(c.tp + fn == int(y.sum()))
        assert np.all(c.fp + tn == int((y == 0).sum()))
        assert np.all((c.tp >= 0) & (fn >= 0) & (c.fp >= 0) & (tn >= 0))


@given(labeled_feature())
def test_p6_monotone(data: tuple[np.ndarray, np.ndarray]) -> None:
    x, y = data
    c = confusion_curve(x, y, "upper")
    order = np.argsort(c.thresholds)  # threshold rising
    tpr, fpr = c.tp[order] / c.P, c.fp[order] / c.N
    assert np.all(np.diff(tpr) <= 0) and np.all(np.diff(fpr) <= 0)
    # and the counts match a direct evaluation of x >= t at every threshold
    for t, tp, fp in zip(c.thresholds, c.tp, c.fp, strict=True):
        assert tp == int(((x >= t) & (y == 1)).sum()) and fp == int(((x >= t) & (y == 0)).sum())
