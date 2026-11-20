"""Logistic regression (spec §8.1): L2, L1 or elastic net via scikit-learn's ``l1_ratio``.

Tolerances are tight (1e-10) so repeated fits agree to well below 1e-9 (risk R5).
"""

from __future__ import annotations

import math
import warnings

import numpy as np
from numpy.typing import NDArray
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression

from ecw.core.models import LinearFit
from ecw.core.models.diagnostics import is_separable

TOL = 1e-10
MAX_ITER = 100_000


def fit_logistic(
    Z: NDArray[np.float64],
    y: NDArray[np.int8],
    *,
    C: float = 1.0,
    l1_ratio: float = 0.0,
    class_weight: str | None = None,
    seed: int,
) -> LinearFit:
    if not math.isfinite(C) and is_separable(Z, y):
        raise ValueError(
            "The classes are perfectly separable on Train; an unregularized fit "
            "has no finite solution. Use regularization (a finite C)."
        )
    solver = "lbfgs" if l1_ratio == 0.0 else "saga"
    model = LogisticRegression(
        C=C,
        l1_ratio=l1_ratio,
        solver=solver,
        tol=TOL,
        max_iter=MAX_ITER,
        class_weight=class_weight,
        random_state=seed,
    )
    notes: list[str] = []
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", ConvergenceWarning)
        model.fit(Z, y)
    if any(issubclass(w.category, ConvergenceWarning) for w in caught):
        notes.append("not_converged")
    return LinearFit(
        "logistic",
        np.asarray(model.coef_[0], dtype=np.float64),
        float(model.intercept_[0]),
        {"C": C, "l1_ratio": l1_ratio, "class_weight": class_weight, "seed": seed},
        tuple(notes),
    )
