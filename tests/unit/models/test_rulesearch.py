"""M6-T11: two-feature rule search (REQ-8.1-03, REQ-8.4-03, S11 single seed)."""

from __future__ import annotations

import itertools

import numpy as np

from ecw.core.criteria import CriterionSpec
from ecw.core.rule_model import Condition, RuleModel
from ecw.core.rulesearch import GRID_SIZE, TOP_K, quantile_grid, search_pairs
from tests.unit.models.helpers import train_mask, xy


def test_counts_equal_bruteforce() -> None:
    rng = np.random.default_rng(0)
    X = np.round(rng.normal(size=(200, 2)), 1)
    X[rng.random(X.shape) < 0.05] = np.nan
    y = (rng.random(200) < 0.4).astype(np.int8)
    res = search_pairs(
        X, y, None, None, ["a", "b"], CriterionSpec("youden"), grid_size=8, keep_all=True
    )
    grids = [quantile_grid(X[:, j], 8) for j in range(2)]
    seen = 0
    for (ta, tb), (oa, ob), combo in itertools.product(
        itertools.product(*grids), itertools.product((">=", "<"), repeat=2), ("AND", "OR")
    ):
        c1, c2 = Condition("a", oa, ta), Condition("b", ob, tb)
        clauses = [[c1, c2]] if combo == "AND" else [[c1], [c2]]
        pred = RuleModel(clauses, features=("a", "b")).predict(X)
        tp, fp = int((pred & (y == 1)).sum()), int((pred & (y == 0)).sum())
        assert res.all_counts[(ta, tb, oa, ob, combo)] == (tp, fp)
        seen += 1
    assert seen == len(res.all_counts)


def test_grid_and_top20_rescored() -> None:
    X, y, names = xy("D09")
    tr = train_mask(len(y), 0.6, seed=4)
    res = search_pairs(X[tr], y[tr], X[~tr], y[~tr], names, CriterionSpec("youden"))
    assert GRID_SIZE == 50 and TOP_K == 20
    assert len(quantile_grid(X[tr, 0], 50)) <= 50
    assert len(res.candidates) == 20
    for c in res.candidates:
        pred = c.rule.predict(X[~tr])
        assert c.validation["tp"] == int((pred & (y[~tr] == 1)).sum())


def test_top20_follow_the_criterion() -> None:
    X, y, names = xy("D09")
    res = search_pairs(X, y, X, y, names, CriterionSpec("target_fpr", {"alpha": 0.05}))
    assert all(c.train["fpr"] <= 0.05 + 1e-12 for c in res.candidates)
    tprs = [c.train["tpr"] for c in res.candidates]
    assert tprs == sorted(tprs, reverse=True)


def test_all_pairs_count_and_progress() -> None:
    rng = np.random.default_rng(1)
    X = rng.normal(size=(300, 6))
    y = (X[:, 0] + rng.normal(size=300) > 0).astype(np.int8)
    seen: list[float] = []
    res = search_pairs(
        X, y, None, None, [f"f{i}" for i in range(6)], CriterionSpec("youden"), progress=seen.append
    )
    assert res.pairs_evaluated == 15 and seen[-1] == 1.0


def test_manual_falls_back_to_youden() -> None:
    X, y, names = xy("D09")
    a = search_pairs(X, y, None, None, names, CriterionSpec("manual", {"index": 0}))
    b = search_pairs(X, y, None, None, names, CriterionSpec("youden"))
    assert a.criterion == "youden" and [c.rule.text() for c in a.candidates] == [
        c.rule.text() for c in b.candidates
    ]


def test_d09_top_rule() -> None:
    X, y, names = xy("D09")
    top = search_pairs(X, y, None, None, names, CriterionSpec("youden")).candidates[0].rule
    assert len(top.clauses) == 1 and len(top.clauses[0]) == 2
    conds = {c.feature: c for c in top.clauses[0]}
    assert conds["distance_m"].op == "<" and abs(conds["distance_m"].threshold - 20) < 3
    assert conds["angle_deg"].op == ">=" and abs(conds["angle_deg"].threshold - 2) < 1
