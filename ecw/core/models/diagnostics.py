"""Model warnings (spec §14.5 E5, §4 V12 in linear models)."""

from __future__ import annotations

from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import linprog

from ecw.core.correlate import pairwise_pearson, pairwise_spearman
from ecw.core.warnings import Warning

COLLINEAR = 0.95


def is_separable(Z: NDArray[np.float64], y: NDArray[np.int8]) -> bool:
    """True if a hyperplane separates the classes strictly (linear feasibility problem)."""
    s = np.where(np.asarray(y) == 1, 1.0, -1.0)
    n, k = Z.shape
    # find w, b with s_i (w·z_i + b) >= 1
    A = -(s[:, None] * np.column_stack([Z, np.ones(n)]))
    res = linprog(
        np.zeros(k + 1), A_ub=A, b_ub=-np.ones(n), bounds=[(None, None)] * (k + 1), method="highs"
    )
    return bool(res.status == 0)


def separation_warning(Z: NDArray[np.float64], y: NDArray[np.int8]) -> Warning | None:
    if not is_separable(Z, y):
        return None
    return Warning(
        "perfect_separation",
        "warning",
        "The classes are perfectly separated on Train; coefficients are limited only "
        "by regularization.",
        "model",
    )


def collinearity(X: NDArray[np.float64], names: list[str]) -> Warning | None:
    p, s = pairwise_pearson(X), pairwise_spearman(X)
    pairs: list[dict[str, Any]] = []
    names_found: list[str] = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            r = max(abs(p[i, j]), abs(s[i, j]))
            if r > COLLINEAR:
                pairs.append({"pair": [names[i], names[j]], "r": float(r)})
                names_found.append(f"{names[i]} ~ {names[j]}")
    if not pairs:
        return None
    listing = ", ".join(names_found)
    return Warning(
        "collinear_features",
        "warning",
        f"Highly correlated features in this model: {listing}. Their coefficients are "
        "unstable and hard to interpret.",
        "model",
        {"pairs": pairs},
    )
