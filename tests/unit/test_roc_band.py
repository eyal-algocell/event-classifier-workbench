"""M4-T09: ROC confidence band (REQ-9.1-06)."""

from __future__ import annotations

import numpy as np
from scipy import stats

from ecw.core.bootstrap import ROC_GRID, roc_band, tpr_on_grid
from ecw.core.roc import confusion_curve

RNG = np.random.default_rng(41)
Y = np.repeat([0, 1], 1000).astype(np.int8)
X = RNG.normal(size=2000) + 1.5 * Y


def test_grid_and_band() -> None:
    assert np.array_equal(ROC_GRID, np.linspace(0, 1, 101))
    b = roc_band(X, Y, "upper", B=300, seed=1)
    emp = tpr_on_grid(confusion_curve(X, Y, "upper"))
    assert np.all(b.lower <= emp + 1e-12) and np.all(emp <= b.upper + 1e-12)
    assert b.lower[-1] == b.upper[-1] == 1.0
    assert np.all(np.diff(b.lower) >= 0) and np.all(np.diff(b.upper) >= 0)


def test_analytical_curve_mostly_inside() -> None:
    b = roc_band(X, Y, "upper", B=300, seed=2)
    f = ROC_GRID[1:-1]
    truth = stats.norm.sf(stats.norm.isf(f) - 1.5)
    inside = (b.lower[1:-1] <= truth) & (truth <= b.upper[1:-1])
    assert inside.sum() >= 90


def test_vertical_segment_takes_the_top() -> None:
    x = np.array([0.0, 1.0, 1.0, 2.0])
    y = np.array([0, 1, 1, 1], dtype=np.int8)
    g = tpr_on_grid(confusion_curve(x, y, "upper"))
    assert g[0] == 1.0  # at FPR 0 all three positives are already caught
