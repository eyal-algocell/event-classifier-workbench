"""M6-T13..T15: manual selection and max features, L1 path, forward stepwise
(REQ-8.3-01..04)."""

from __future__ import annotations

import numpy as np
import pytest
from sklearn.linear_model import LogisticRegression

from ecw.core.preprocess import Preprocessor
from ecw.core.selection import (
    MAX_FEATURES,
    TooManyFeatures,
    candidate_order,
    check_limit,
    forward_stepwise,
    l1_path,
)
from tests.unit.models.helpers import train_mask, xy


def test_max_features_default() -> None:
    assert MAX_FEATURES == 5
    check_limit(["a"] * 5)
    with pytest.raises(TooManyFeatures) as e:
        check_limit(["a", "b", "c", "d", "e", "f"])
    assert e.value.limit == 5
    check_limit(list("abcdef"), limit=6)


def test_sorted_candidates() -> None:
    ranking = [
        {"feature": "b", "auc_corrected": 0.9, "excluded": False},
        {"feature": "a", "auc_corrected": 0.7, "excluded": False},
        {"feature": "k", "auc_corrected": 0.5, "excluded": True},
    ]
    assert candidate_order(ranking) == ["b", "a"]


def _d06_with_noise() -> tuple[np.ndarray, np.ndarray, list[str]]:
    X, y, names = xy("D06")
    rng = np.random.default_rng(0)
    noise = rng.normal(size=(len(y), 3))
    return np.column_stack([X, noise]), y, names + ["n1", "n2", "n3"]


def test_path_vs_sklearn() -> None:
    X, y, names = xy("D17")
    keep = ~np.isnan(X).any(axis=1)
    X, y = X[keep], y[keep]
    tr = train_mask(len(y), 0.6, seed=1)
    pre = Preprocessor.fit(X[tr], names)
    path = l1_path(
        pre.transform(X[tr]), y[tr], pre.transform(X[~tr]), y[~tr], names, n_steps=30, seed=1
    )
    assert len(path) == 30
    step = path[10]
    ref = LogisticRegression(
        C=step["C"], l1_ratio=1.0, solver="saga", tol=1e-10, max_iter=100_000, random_state=1
    ).fit(pre.transform(X[tr]), y[tr])
    assert step["features"] == [n for n, c in zip(names, ref.coef_[0], strict=True) if c != 0]
    counts = [len(s["features"]) for s in path]
    assert counts[-1] >= counts[0]
    assert {"val_auc", "val_pauc", "over_limit"} <= set(step)
    assert all(s["over_limit"] == (len(s["features"]) > 5) for s in path)


def test_informative_features_enter_first() -> None:
    X, y, names = _d06_with_noise()
    tr = train_mask(len(y), 0.6, seed=2)
    pre = Preprocessor.fit(X[tr], names)
    path = l1_path(
        pre.transform(X[tr]), y[tr], pre.transform(X[~tr]), y[~tr], names, n_steps=30, seed=1
    )
    first_noise = next(i for i, s in enumerate(path) if set(s["features"]) & {"n1", "n2", "n3"})
    assert set(path[first_noise - 1]["features"]) >= {"f1", "f2", "f3"}


def test_stop_rules() -> None:
    X, y, names = _d06_with_noise()
    tr = train_mask(len(y), 0.6, seed=3)
    r = forward_stepwise(X[tr], y[tr], X[~tr], y[~tr], names, target_fpr=None, seed=1)
    assert r.selected == ["f1", "f2", "f3"] or sorted(r.selected) == ["f1", "f2", "f3"]
    assert r.stopped == "gain_below_0.005"
    assert len(r.trace) == len(r.selected) + 1 and all("gain" in t for t in r.trace)
    capped = forward_stepwise(
        X[tr], y[tr], X[~tr], y[~tr], names, target_fpr=None, seed=1, max_features=2
    )
    assert capped.stopped == "max_features" and len(capped.selected) == 2


def test_each_step_takes_the_largest_gain() -> None:
    from sklearn.metrics import roc_auc_score

    X, y, names = _d06_with_noise()
    tr = train_mask(len(y), 0.6, seed=4)
    r = forward_stepwise(
        X[tr], y[tr], X[~tr], y[~tr], names, target_fpr=None, seed=1, max_features=1
    )
    scores = {}
    for j, n in enumerate(names):
        pre = Preprocessor.fit(X[tr][:, [j]], [n])
        m = LogisticRegression(C=1.0, tol=1e-10, max_iter=100_000).fit(
            pre.transform(X[tr][:, [j]]), y[tr]
        )
        scores[n] = roc_auc_score(y[~tr], m.decision_function(pre.transform(X[~tr][:, [j]])))
    assert r.selected == [max(scores, key=scores.get)]  # type: ignore[arg-type]
