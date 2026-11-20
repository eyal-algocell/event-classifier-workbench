"""Shallow decision tree exported as an AND/OR rule list (spec §8.1, §8.5).

Depth 2 is fitted by exhaustive search: every root split, and for each side the best
second split or none, over the candidate thresholds of every feature, minimizing the
total (weighted) Gini impurity. Greedy CART cannot find interactions such as XOR, where
no single split helps on its own (S12; user ruling in docs/DECISIONS.md). Depths 1, 3
and 4 are fitted by scikit-learn's CART.

ECW then reads the tree, merges sibling leaves that predict the same class, keeps the
positive leaves as clauses, and recomputes every leaf statistic with its own float64
evaluator (N33). Missing values are imputed with Train medians, which the exported rules
carry.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray
from sklearn.tree import DecisionTreeClassifier

from ecw.core.rule_model import Condition, RuleModel

MAX_CANDIDATES = 50  # thresholds per feature for the exhaustive depth-2 search
_EPS = 1e-12  # an alternative must beat the simpler tree by more than this


@dataclass(frozen=True)
class TreeFit:
    rules: RuleModel  # positive leaves
    leaves: list[tuple[tuple[Condition, ...], float]]  # every leaf with its Train event share
    depth: int
    method: Literal["optimal", "cart"] = "cart"
    partition: tuple[tuple[Condition, ...], ...] = ()  # leaves before sibling merging

    def score(self, X: NDArray[np.float64]) -> NDArray[np.float64]:
        """Share of true events in the leaf each row falls into (Train)."""
        out = np.full(len(X), np.nan)
        for conds, p in self.leaves:
            hit = RuleModel([conds], self.rules.features, self.rules.impute).predict(X)
            out[hit] = p
        return out


@dataclass(frozen=True)
class _Node:
    cls: int = 0  # leaf class (leaves only)
    feature: int = -1  # -1 marks a leaf
    threshold: float = 0.0
    left: _Node | None = None  # x <= threshold
    right: _Node | None = None  # x > threshold


def split_candidates(x: NDArray[np.float64]) -> NDArray[np.float64]:
    """Midpoints between consecutive distinct values; at most MAX_CANDIDATES of them,
    the ones nearest the evenly spaced quantiles when there are more."""
    v = np.asarray(x, dtype=np.float64)
    u = np.unique(v[~np.isnan(v)])
    if u.size < 2:
        return np.empty(0)
    mids = u[:-1] + (u[1:] - u[:-1]) / 2
    mids = np.where(mids >= u[1:], u[:-1], mids)  # adjacent floats: keep the lower value
    if mids.size > MAX_CANDIDATES:
        qs = np.quantile(v[~np.isnan(v)], np.linspace(0, 1, MAX_CANDIDATES + 2)[1:-1])
        hi = np.clip(np.searchsorted(mids, qs), 1, mids.size - 1)
        lo = hi - 1
        pick = np.where(qs - mids[lo] <= mids[hi] - qs, lo, hi)
        mids = np.unique(mids[pick])
    return mids


def _gini(p: NDArray[np.float64], q: NDArray[np.float64]) -> NDArray[np.float64]:
    n = p + q
    with np.errstate(invalid="ignore", divide="ignore"):
        g = n - (p * p + q * q) / n
    return np.asarray(np.where(n > 0, g, 0.0), dtype=np.float64)


def _weights(y: NDArray[np.int8], class_weight: str | None) -> NDArray[np.float64]:
    w = np.ones(len(y))
    if class_weight == "balanced":
        classes, counts = np.unique(y, return_counts=True)
        for c, k in zip(classes, counts, strict=True):
            w[y == c] = len(y) / (len(classes) * k)
    elif class_weight is not None:
        raise ValueError(f"unknown class_weight {class_weight!r}")
    return w


def _leaf(mask: NDArray[np.bool_], y: NDArray[np.int8], w: NDArray[np.float64]) -> _Node:
    p = float(w[mask & (y == 1)].sum())
    q = float(w[mask & (y != 1)].sum())
    return _Node(cls=1 if p > q else 0)


def _optimal_depth2(
    Xf: NDArray[np.float64], y: NDArray[np.int8], w: NDArray[np.float64], min_leaf: int
) -> _Node:
    n, d = Xf.shape
    cands = [split_candidates(Xf[:, j]) for j in range(d)]
    bins = [np.searchsorted(c, Xf[:, j], side="left") for j, c in enumerate(cands)]
    # x <= cands[j][k]  <=>  bins[j] <= k
    wp = np.where(y == 1, w, 0.0)
    wn = np.where(y == 1, 0.0, w)
    ones = np.ones(n)
    all_rows = np.ones(n, dtype=bool)
    best_val = float(_gini(np.array(wp.sum()), np.array(wn.sum())))
    best: tuple[int, int, tuple[int, int] | None, tuple[int, int] | None] | None = None
    best_size = 1

    for f in range(d):
        K = cands[f].size
        if K == 0:
            continue
        side_val: dict[str, NDArray[np.float64]] = {}
        side_arg: dict[str, list[tuple[int, int] | None]] = {}
        root_ok = np.ones(K, dtype=bool)
        for g in range(d):
            G = cands[g].size
            if G == 0:
                continue
            tabs = []
            for vals in (wp, wn, ones):
                t = np.zeros((K + 1, G + 1))
                np.add.at(t, (bins[f], bins[g]), vals)
                tabs.append(t.cumsum(axis=0).cumsum(axis=1))
            quads = []  # per quantity: LL, LR, RL, RR with shape (K, G)
            for cc in tabs:
                tot = cc[-1, -1]
                row = cc[:K, -1:]
                col = cc[-1:, :G]
                ks = cc[:K, :G]
                quads.append((ks, row - ks, col - ks, tot - row - col + ks))
            (pLL, pLR, pRL, pRR), (qLL, qLR, qRL, qRR), (cLL, cLR, cRL, cRR) = quads
            if not side_val:
                cl, cr = tabs[2][:K, -1], tabs[2][-1, -1] - tabs[2][:K, -1]
                root_ok = (cl >= min_leaf) & (cr >= min_leaf)
                pl, ql = tabs[0][:K, -1], tabs[1][:K, -1]
                pr, qr = tabs[0][-1, -1] - pl, tabs[1][-1, -1] - ql
                side_val = {"L": _gini(pl, ql), "R": _gini(pr, qr)}
                side_arg = {"L": [None] * K, "R": [None] * K}
            for which, (pa, qa, ca, pb, qb, cb) in {
                "L": (pLL, qLL, cLL, pLR, qLR, cLR),
                "R": (pRL, qRL, cRL, pRR, qRR, cRR),
            }.items():
                val = _gini(pa, qa) + _gini(pb, qb)
                val = np.where((ca >= min_leaf) & (cb >= min_leaf), val, np.inf)
                s = np.argmin(val, axis=1)
                v = val[np.arange(K), s]
                better = v < side_val[which] - _EPS
                side_val[which] = np.where(better, v, side_val[which])
                for k in np.flatnonzero(better):
                    side_arg[which][k] = (g, int(s[k]))
        total = np.where(root_ok, side_val["L"] + side_val["R"], np.inf)
        for k in np.flatnonzero(total <= total.min() + _EPS):  # ties: fewest leaves wins
            size = 2 + (side_arg["L"][k] is not None) + (side_arg["R"][k] is not None)
            if total[k] < best_val - _EPS or (total[k] <= best_val + _EPS and size < best_size):
                best_val, best_size = float(total[k]), size
                best = (f, int(k), side_arg["L"][k], side_arg["R"][k])

    if best is None:
        return _leaf(all_rows, y, w)
    rf, rk, la, ra = best
    thr = float(cands[rf][rk])
    left_mask, right_mask = Xf[:, rf] <= thr, Xf[:, rf] > thr

    def side(mask: NDArray[np.bool_], arg: tuple[int, int] | None) -> _Node:
        if arg is None:
            return _leaf(mask, y, w)
        g, s = arg
        t = float(cands[g][s])
        return _Node(
            feature=g,
            threshold=t,
            left=_leaf(mask & (Xf[:, g] <= t), y, w),
            right=_leaf(mask & (Xf[:, g] > t), y, w),
        )

    return _Node(feature=rf, threshold=thr, left=side(left_mask, la), right=side(right_mask, ra))


def _cart(
    Xf: NDArray[np.float64],
    y: NDArray[np.int8],
    depth: int,
    min_leaf: int | float,
    class_weight: str | None,
    seed: int,
) -> _Node:
    tree = DecisionTreeClassifier(
        max_depth=depth, min_samples_leaf=min_leaf, class_weight=class_weight, random_state=seed
    ).fit(Xf, y)
    t = tree.tree_
    classes = tree.classes_

    def build(node: int) -> _Node:
        left, right = int(t.children_left[node]), int(t.children_right[node])
        if left == -1:
            return _Node(cls=int(classes[int(np.argmax(t.value[node][0]))]))
        return _Node(
            feature=int(t.feature[node]),
            threshold=float(t.threshold[node]),
            left=build(left),
            right=build(right),
        )

    return build(0)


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
    y = np.asarray(y, dtype=np.int8)
    medians = {  # an all-missing Train column imputes 0.0, as the Preprocessor does
        f: float(np.nanmedian(X[:, j])) if (~np.isnan(X[:, j])).any() else 0.0
        for j, f in enumerate(names)
    }
    Xf = np.where(np.isnan(X), np.array([medians[f] for f in names]), X)
    method: Literal["optimal", "cart"]
    if depth == 2:
        m = min_leaf if isinstance(min_leaf, int) else math.ceil(min_leaf * len(y))
        root = _optimal_depth2(Xf, y, _weights(y, class_weight), max(1, m))
        method = "optimal"
    else:
        root = _cart(Xf, y, depth, min_leaf, class_weight, seed)
        method = "cart"

    raw: list[list[Condition]] = []

    def walk(node: _Node, path: list[Condition]) -> list[tuple[list[Condition], int]]:
        if node.feature == -1 or node.left is None or node.right is None:
            raw.append(path)
            return [(path, node.cls)]
        f, thr = names[node.feature], node.threshold
        out = walk(node.left, [*path, Condition(f, "<=", thr)]) + walk(
            node.right, [*path, Condition(f, ">", thr)]
        )
        if len(out) == 2 and out[0][1] == out[1][1]:  # sibling leaves agree: merge
            return [(path, out[0][1])]
        return out

    leaves = walk(root, [])
    pos_leaves = [_simplify(p) for p, c in leaves if c == 1]
    rules = RuleModel(pos_leaves, tuple(names), medians)
    stats = []
    for p, _ in leaves:
        conds = _simplify(p)
        hit = RuleModel([conds], tuple(names)).predict(Xf)
        share = float(y[hit].mean()) if hit.any() else float("nan")
        stats.append((conds, share))
    partition = tuple(_simplify(p) for p in raw)
    return TreeFit(rules, stats, depth, method, partition)


def tree_impurity(fit: TreeFit, X: NDArray[np.float64], y: NDArray[np.int8]) -> float:
    """Total unweighted Gini impurity, sum over leaves of n - (p² + q²)/n, of the fitted
    partition (before sibling merging)."""
    total = 0.0
    for conds in fit.partition:
        hit = RuleModel([conds], fit.rules.features, fit.rules.impute).predict(X)
        p = float((y[hit] == 1).sum())
        q = float(hit.sum()) - p
        total += float(_gini(np.array(p), np.array(q)))
    return total
