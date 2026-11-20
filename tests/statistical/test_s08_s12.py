"""M6-T23: model statistical validation S8–S12 (spec §14.4).

S8/S9 tolerances were calibrated with scikit-learn by scripts/calibrate_tolerances.py and
frozen in the truth files; tests read them and require >= 97% of replications within
(see DECISIONS.md "Tolerance calibrations").
"""

from __future__ import annotations

import numpy as np
import pytest
from sklearn.metrics import roc_auc_score

from ecw.core.ci import delong_paired
from ecw.core.criteria import CriterionSpec
from ecw.core.models.diagnostics import collinearity
from ecw.core.models.fitted import fit_and_freeze
from ecw.core.models.logistic import fit_logistic
from ecw.core.models.tree import fit_tree_rules
from ecw.core.preprocess import Preprocessor
from ecw.core.rulesearch import search_pairs
from ecw.synth import generate
from ecw.synth.truth import read_truth
from tests.helpers.datasets import DATA

pytestmark = pytest.mark.statistical
SEED = 960_000
SHARE = 0.97


def split(ds, r: int):  # type: ignore[no-untyped-def]
    cols = [c for c in ds.frame.columns if c != "label"]
    X, y = ds.frame[cols].to_numpy(), ds.frame["label"].to_numpy(dtype=np.int8)
    tr = np.random.default_rng(r).random(len(y)) < 0.6
    return X, y, cols, tr


def tol(name: str, key: str) -> float:
    return float(read_truth(DATA / f"{name}.truth.json")["tolerances"][key]["value"])


def lr(X, y, cols, tr):  # type: ignore[no-untyped-def]
    fm = fit_and_freeze(
        "logistic",
        X[tr],
        y[tr],
        X[~tr],
        y[~tr],
        cols,
        CriterionSpec("youden"),
        seed=1,
        settings={"C": 1.0},
    )
    w = np.array([t.coef for t in fm.model.terms if t.kind == "linear"])
    return fm, w, roc_auc_score(y[~tr], fm.model.score(X[~tr]))


def test_s8_direction_and_auc() -> None:
    t = tol("D06", "S8_auc")
    ok_cos = ok_auc = 0
    for r in range(500):
        ds = generate("D06", seed=SEED + r)
        X, y, cols, tr = split(ds, r)
        _, w, auc = lr(X, y, cols, tr)
        ok_cos += float(w @ np.ones(3) / (np.linalg.norm(w) * np.sqrt(3))) >= 0.99
        ok_auc += abs(auc - ds.truth["combined"]["auc"]) <= t
    assert ok_cos / 500 >= 0.99, ok_cos / 500
    assert ok_auc / 500 >= SHARE, ok_auc / 500


def test_s9_suppressor() -> None:
    t_ratio, t_auc = tol("D07", "S9_ratio"), tol("D07", "S9_auc")
    ok_ratio = ok_auc = 0
    for r in range(500):
        ds = generate("D07", seed=SEED + r)
        X, y, cols, tr = split(ds, r)
        _, w, auc = lr(X, y, cols, tr)
        ok_ratio += abs(w[1] / w[0] + 0.8) <= t_ratio
        ok_auc += abs(auc - ds.truth["combined"]["auc"]) <= t_auc
    assert ok_ratio / 500 >= SHARE, ok_ratio / 500
    assert ok_auc / 500 >= SHARE, ok_auc / 500


def test_s10_no_gain() -> None:
    not_sig = 0
    for r in range(500):
        ds = generate("D08", seed=SEED + r)
        X, y, cols, tr = split(ds, r)
        fm, _, _ = lr(X, y, cols, tr)
        p = delong_paired(y[~tr], fm.model.score(X[~tr]), X[~tr, 0]).p
        not_sig += p > 0.05
        assert collinearity(X[tr], cols) is not None
    assert not_sig / 500 >= 0.90, not_sig / 500


def _and_rule_ok(clauses) -> bool:  # type: ignore[no-untyped-def]
    for clause in clauses:
        conds = {c.feature: c for c in clause}
        if len(clause) == 2 and set(conds) == {"distance_m", "angle_deg"}:
            d, a = conds["distance_m"], conds["angle_deg"]
            return (
                d.op in ("<", "<=")
                and abs(d.threshold - 20) <= 1.5
                and a.op in (">", ">=")
                and abs(a.threshold - 2) <= 0.5
            )
    return False


def test_s11_rule_recovery() -> None:
    tree_ok = search_ok = 0
    reps = 200
    for r in range(reps):
        ds = generate("D09", seed=SEED + r)
        X, y, cols, tr = split(ds, r)
        tree_ok += _and_rule_ok(fit_tree_rules(X[tr], y[tr], cols, depth=2, seed=0).rules.clauses)
        top = search_pairs(X[tr], y[tr], None, None, cols, CriterionSpec("youden")).candidates[0]
        search_ok += _and_rule_ok(top.rule.clauses)
    assert tree_ok / reps >= 0.95, tree_ok / reps
    assert search_ok / reps >= 0.95, search_ok / reps


def test_s12_linear_and_interaction() -> None:
    ok = 0
    for r in range(500):
        ds = generate("D10", seed=SEED + r)
        X, y, cols, tr = split(ds, r)
        pre = Preprocessor.fit(X[tr], cols)
        lin = fit_logistic(pre.transform(X[tr]), y[tr], seed=1)
        lin_auc = roc_auc_score(y[~tr], lin.decision(pre.transform(X[~tr])))
        pre2 = Preprocessor.fit(X[tr], cols, pairs="all")
        inter = fit_logistic(pre2.transform(X[tr]), y[tr], seed=1)
        int_auc = roc_auc_score(y[~tr], inter.decision(pre2.transform(X[~tr])))
        ok += (lin_auc < 0.55) and (int_auc > 0.90)
    assert ok / 500 >= 0.99, ok / 500


def test_s12_depth2_tree() -> None:
    """Depth-2 tree (exhaustive search, DECISIONS M6-T10) on XOR: AUC > 0.90 in ≥ 99%."""
    ok = 0
    for r in range(200):
        ds = generate("D10", seed=SEED + r)
        X, y, cols, tr = split(ds, r)
        fit = fit_tree_rules(X[tr], y[tr], cols, depth=2, seed=0)
        ok += roc_auc_score(y[~tr], fit.score(X[~tr])) > 0.90
    assert ok / 200 >= 0.99, ok / 200
