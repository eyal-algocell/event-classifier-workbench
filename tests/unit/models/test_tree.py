"""M6-T10: decision tree to rules (REQ-8.1-04, S11/S12 single seed)."""

from __future__ import annotations

import numpy as np
import pytest
from sklearn.metrics import roc_auc_score
from sklearn.tree import DecisionTreeClassifier

from ecw.core.models.tree import fit_tree_rules
from ecw.core.rule_model import Condition, RuleModel
from tests.unit.models.helpers import train_mask, xy


@pytest.mark.parametrize("depth", [0, 5])
def test_depth_bounds(depth: int) -> None:
    X, y, names = xy("D09")
    with pytest.raises(ValueError, match="depth"):
        fit_tree_rules(X, y, names, depth=depth, seed=0)


def test_dnf_matches_tree() -> None:
    X, y, names = xy("D09")
    fit = fit_tree_rules(X, y, names, depth=3, seed=0)
    ref = DecisionTreeClassifier(max_depth=3, random_state=0).fit(X, y).predict(X).astype(bool)
    pred = fit.rules.predict(X)
    near = np.zeros(len(y), dtype=bool)
    for c in fit.rules.clauses:
        for cond in c:
            j = names.index(cond.feature)
            near |= np.abs(X[:, j] - cond.threshold) <= 1e-6 * max(1.0, abs(cond.threshold))
    assert np.array_equal(pred[~near], ref[~near])


def test_depth2_has_at_most_four_clauses_of_two_conditions() -> None:
    X, y, names = xy("D09")
    rules = fit_tree_rules(X, y, names, depth=2, seed=0).rules
    assert len(rules.clauses) <= 4 and all(len(c) <= 2 for c in rules.clauses)


def test_adjacent_leaves_with_same_class_merge() -> None:
    x = np.array([[1.0, 0.0], [2.0, 5.0], [6.0, 0.0], [7.0, 5.0]] * 25)
    y = np.array([1, 1, 0, 0] * 25, dtype=np.int8)
    rules = fit_tree_rules(x, y, ["x", "y"], depth=2, seed=0).rules
    assert rules.text() == "IF x ≤ 4 THEN true"  # one leaf after merging the y split


def test_d09_recovers_and_rule() -> None:
    X, y, names = xy("D09")
    rules = fit_tree_rules(X, y, names, depth=2, seed=0).rules
    and_clauses = [c for c in rules.clauses if len(c) == 2]
    assert and_clauses
    conds = {c.feature: c for c in and_clauses[0]}
    assert abs(conds["distance_m"].threshold - 20) < 3 and conds["distance_m"].op in ("<", "<=")
    assert abs(conds["angle_deg"].threshold - 2) < 1 and conds["angle_deg"].op in (">", ">=")


def test_d10_depth2_tree_auc() -> None:
    X, y, names = xy("D10")
    tr = train_mask(len(y), 0.6, seed=3)
    fit = fit_tree_rules(X[tr], y[tr], names, depth=2, seed=0)
    assert roc_auc_score(y[~tr], fit.score(X[~tr])) > 0.85


def test_nan_imputed_with_train_median() -> None:
    X, y, names = xy("D09")
    fit = fit_tree_rules(X, y, names, depth=2, seed=0)
    Xn = X[:3].copy()
    Xn[:, 0] = np.nan
    filled = Xn.copy()
    filled[:, 0] = np.median(X[:, 0])
    assert np.array_equal(fit.rules.predict(Xn), fit.rules.predict(filled))
    assert fit.rules.impute == {
        "distance_m": float(np.median(X[:, 0])),
        "angle_deg": float(np.median(X[:, 1])),
    }


def test_rule_model_basics() -> None:
    r = RuleModel(
        [[Condition("a", "<", 1.0), Condition("b", ">", 2.0)], [Condition("c", ">=", 3.0)]],
        features=("a", "b", "c"),
    )
    X = np.array([[0.0, 3.0, 0.0], [5.0, 0.0, 9.0], [5.0, 0.0, 0.0], [np.nan, 3.0, 0.0]])
    assert r.predict(X).tolist() == [True, True, False, False]
