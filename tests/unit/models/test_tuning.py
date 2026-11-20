"""M6-T08: hyperparameter selection (REQ-8.4-01, REQ-7.5-04)."""

from __future__ import annotations

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from ecw.core.models.tuning import C_GRID, select_validation_metric, tune_logistic
from ecw.core.preprocess import Preprocessor
from tests.unit.models.helpers import train_mask, xy

X, Y, NAMES = xy("D06")
TR = train_mask(len(Y), 0.6, seed=1)
VA = ~TR
PRE = Preprocessor.fit(X[TR], NAMES)
ZT, ZV = PRE.transform(X[TR]), PRE.transform(X[VA])


def test_default_grid() -> None:
    assert len(C_GRID) == 13 and C_GRID[0] == 1e-3 and C_GRID[-1] == 1e3
    assert np.allclose(np.diff(np.log10(C_GRID)), 0.5)


def test_selection_metric() -> None:
    assert select_validation_metric(None) == ("auc", None)
    assert select_validation_metric(0.05) == ("pauc", 0.05)


def test_chosen_c_is_validation_argmax() -> None:
    r = tune_logistic(ZT, Y[TR], ZV, Y[VA], target_fpr=None, seed=1)
    scores = []
    for c in C_GRID:
        m = LogisticRegression(C=c, tol=1e-10, max_iter=100_000).fit(ZT, Y[TR])
        scores.append(roc_auc_score(Y[VA], m.decision_function(ZV)))
    best = max(scores)
    candidates = [c for c, s in zip(C_GRID, scores, strict=True) if s >= best - 1e-12]
    assert r.best["C"] == min(candidates)  # ties: the more regularized model
    assert np.allclose([g["score"] for g in r.grid], scores, rtol=0, atol=1e-12)


def test_test_rows_never_used() -> None:
    seen: list[int] = []
    pool = np.flatnonzero(~(np.arange(len(Y)) % 5 == 0))  # every 5th row plays "Test"
    Zp = PRE.transform(X[pool])
    folds = [
        (
            np.arange(len(pool))[np.arange(len(pool)) % 3 != f],
            np.arange(len(pool))[np.arange(len(pool)) % 3 == f],
        )
        for f in range(3)
    ]
    r = tune_logistic(Zp, Y[pool], None, None, folds=folds, seed=1, on_rows=seen.extend)
    assert r.cv and max(seen) < len(pool)  # only indices into the Train ∪ Validation pool
    assert len(r.grid) == 13
