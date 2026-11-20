"""M6-T04: logistic regression vs scikit-learn (REQ-8.1-01, R7)."""

from __future__ import annotations

import subprocess
import sys
import time

import numpy as np
import pytest
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ecw.core.models.logistic import fit_logistic
from ecw.core.preprocess import Preprocessor
from tests.unit.models.helpers import xy

SETTINGS = [
    {"l1_ratio": 0.0, "C": 0.01},
    {"l1_ratio": 0.0, "C": 1.0},
    {"l1_ratio": 0.0, "C": 100.0},
    {"l1_ratio": 1.0, "C": 1.0},
    {"l1_ratio": 0.5, "C": 1.0},
    {"l1_ratio": 0.0, "C": 1.0, "class_weight": "balanced"},
]


@pytest.mark.parametrize("dataset_id", ["D06", "D07", "D17"])
@pytest.mark.parametrize("settings", SETTINGS, ids=str)
def test_r7_coefficients_vs_sklearn(dataset_id: str, settings: dict) -> None:  # type: ignore[type-arg]
    X, y, names = xy(dataset_id)
    keep = ~np.isnan(X).any(axis=1)
    X, y = X[keep], y[keep]
    pre = Preprocessor.fit(X, names)
    fit = fit_logistic(pre.transform(X), y, seed=3, **settings)
    solver = "lbfgs" if settings["l1_ratio"] == 0.0 else "saga"
    ref = make_pipeline(
        StandardScaler(),
        LogisticRegression(
            C=settings["C"],
            l1_ratio=settings["l1_ratio"],
            solver=solver,
            tol=1e-10,
            max_iter=100_000,
            class_weight=settings.get("class_weight"),
            random_state=3,
        ),
    ).fit(X, y)
    lr = ref[-1]
    np.testing.assert_allclose(fit.coef, lr.coef_[0], rtol=1e-6, atol=1e-9)
    assert abs(fit.intercept - lr.intercept_[0]) <= 1e-6 * max(1.0, abs(lr.intercept_[0]))


def test_l1_gives_exact_zeros() -> None:
    X, y, names = xy("D17")
    keep = ~np.isnan(X).any(axis=1)
    pre = Preprocessor.fit(X[keep], names)
    fit = fit_logistic(pre.transform(X[keep]), y[keep], l1_ratio=1.0, C=0.002, seed=1)
    assert (fit.coef == 0).any() and fit.nonzero == [i for i, c in enumerate(fit.coef) if c != 0]


def test_deterministic_across_processes() -> None:
    code = (
        "from tests.unit.models.helpers import xy\n"
        "from ecw.core.preprocess import Preprocessor\n"
        "from ecw.core.models.logistic import fit_logistic\n"
        "X, y, n = xy('D06'); p = Preprocessor.fit(X, n)\n"
        "f = fit_logistic(p.transform(X), y, l1_ratio=0.5, C=1.0, seed=4)\n"
        "print(repr(list(f.coef)), repr(f.intercept))\n"
    )
    a = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    ).stdout
    b = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    ).stdout
    assert a == b


@pytest.mark.perf
def test_fit_time_10k_by_5() -> None:
    X, y, names = xy("D17", n=10_000)
    X = np.nan_to_num(X[:, :5])
    pre = Preprocessor.fit(X, names[:5])
    t = time.perf_counter()
    fit_logistic(pre.transform(X), y, l1_ratio=0.0, C=1.0, seed=1)
    assert time.perf_counter() - t <= 2.0
