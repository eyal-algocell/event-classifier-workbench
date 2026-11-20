"""Shallow decision tree exported as an AND/OR rule list (spec §8.1, §8.5).

scikit-learn only fits. ECW reads the tree, merges sibling leaves that predict the same
class, keeps the positive leaves as clauses, and recomputes every leaf statistic with
its own float64 evaluator (N33). Missing values are imputed with Train medians, which
the exported rules carry.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from sklearn.tree import DecisionTreeClassifier

from ecw.core.rule_model import Condition, RuleModel


@dataclass(frozen=True)
class TreeFit:
    rules: RuleModel  # positive leaves
    leaves: list[tuple[tuple[Condition, ...], float]]  # every leaf with its Train TPR share
    depth: int

    def score(self, X: NDArray[np.float64]) -> NDArray[np.float64]:
        """Share of true events in the leaf each row falls into (Train)."""
        model = RuleModel([], self.rules.features, self.rules.impute)
        out = np.full(len(X), np.nan)
        for conds, p in self.leaves:
            hit = RuleModel([conds], model.features, model.impute).predict(X)
            out[hit] = p
        return out


def _simplify(conds: list[Condition]) -> tuple[Condition, ...]:
    upper: dict[str, Condition] = {}
    lower: dict[str, Condition] = {}
    for c in conds:
        if c.op in ("<", "<="):
            if c.feature not in upper or c.threshold < upper[c.feature].threshold:
                upper[c.feature] = c
        elif c.feature not in lower or c.threshold > lower[c.feature].threshold:
            lower[c.feature] = c
    return tuple(list(upper.values()) + list(lower.values()))


def fit_tree_rules(
    X: NDArray[np.float64],
    y: NDArray[np.int8],
    names: list[str],
    *,
    depth: int = 2,
    min_leaf: int | float = 1,
    class_weight: str | None = None,
    seed: int,
) -> TreeFit:
    if not 1 <= depth <= 4:
        raise ValueError("tree depth must be between 1 and 4")
    X = np.asarray(X, dtype=np.float64)
    medians = {f: float(np.nanmedian(X[:, j])) for j, f in enumerate(names)}
    Xf = np.where(np.isnan(X), np.array([medians[f] for f in names]), X)
    tree = DecisionTreeClassifier(
        max_depth=depth, min_samples_leaf=min_leaf, class_weight=class_weight, random_state=seed
    ).fit(Xf, y)
    t = tree.tree_
    classes = tree.classes_

    def walk(node: int, path: list[Condition]) -> list[tuple[list[Condition], int]]:
        left, right = t.children_left[node], t.children_right[node]
        if left == -1:
            return [(path, int(classes[int(np.argmax(t.value[node][0]))]))]
        f, thr = names[t.feature[node]], float(t.threshold[node])
        out = walk(left, [*path, Condition(f, "<=", thr)]) + walk(
            right, [*path, Condition(f, ">", thr)]
        )
        if len(out) == 2 and out[0][1] == out[1][1]:  # sibling leaves agree: merge
            return [(path, out[0][1])]
        return out

    leaves = walk(0, [])
    pos_leaves = [_simplify(p) for p, c in leaves if c == 1]
    rules = RuleModel(pos_leaves, tuple(names), medians)
    stats = []
    for p, _ in leaves:
        conds = _simplify(p)
        hit = RuleModel([conds], tuple(names)).predict(Xf)
        share = float(y[hit].mean()) if hit.any() else float("nan")
        stats.append((conds, share))
    return TreeFit(rules, stats, depth)
