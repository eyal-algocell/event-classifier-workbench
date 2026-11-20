"""M6-T07: separation and collinearity warnings (E5, V12 model link, S10 warning half)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from ecw.core.models.diagnostics import collinearity, separation_warning
from ecw.core.models.logistic import fit_logistic
from tests.unit.models.helpers import xy


def test_e5_perfect_separation() -> None:
    x = np.concatenate([np.linspace(-3, -1, 50), np.linspace(1, 3, 50)])[:, None]
    y = np.array([0] * 50 + [1] * 50, dtype=np.int8)
    fit = fit_logistic(x, y, C=1.0, l1_ratio=0.0, seed=0)
    w = separation_warning(x, y)
    assert w is not None and w.key == "perfect_separation"
    assert w.text == (
        "The classes are perfectly separated on Train; coefficients are limited "
        "only by regularization."
    )
    assert np.isfinite(fit.coef).all()


def test_unregularized_on_separable_data_is_refused() -> None:
    x = np.array([[-1.0], [-2.0], [1.0], [2.0]])
    y = np.array([0, 0, 1, 1], dtype=np.int8)
    with pytest.raises(ValueError, match="regulari"):
        fit_logistic(x, y, C=math.inf, l1_ratio=0.0, seed=0)


def test_collinearity_named() -> None:
    X, _, names = xy("D08")
    w = collinearity(X, names)
    assert w is not None and w.key == "collinear_features"
    assert w.details["pairs"][0]["pair"] == ["f1", "f2"] and w.details["pairs"][0]["r"] > 0.95
    X6, _, n6 = xy("D06")
    assert collinearity(X6, n6) is None
