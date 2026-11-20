"""M6-T19, T20: comparison with the best single feature and the verdict (REQ-8.6-01..04)."""

from __future__ import annotations

import numpy as np
import pytest

from ecw.core.bootstrap import paired_bootstrap, tpr_at_fpr
from ecw.core.ci import delong, delong_paired
from ecw.core.compare import Entry, choose_baseline, compare, verdict
from ecw.core.roc import confusion_curve

RNG = np.random.default_rng(3)
Y = np.repeat([0, 1], 600).astype(np.int8)
BASE = RNG.normal(size=1200) + 1.0 * Y
MODEL = RNG.normal(size=1200) + 1.8 * Y
RULE = RNG.random(1200) < np.where(Y == 1, 0.7, 0.1)


def table():  # type: ignore[no-untyped-def]
    return compare(
        [
            Entry("f1", "baseline", scores=BASE),
            Entry("LR 3", "model", scores=MODEL, n_features=3),
            Entry("rule", "model", predictions=RULE, n_features=2),
        ],
        Y,
        target_fpr=0.1,
        B=300,
        seed=1,
    )


def test_choose_baseline() -> None:
    ranking = [
        {"feature": "a", "auc_corrected": 0.7, "excluded": False},
        {"feature": "b", "auc_corrected": 0.9, "excluded": False},
        {"feature": "c", "auc_corrected": 0.95, "excluded": True},
    ]
    assert choose_baseline(ranking) == "b"
    assert choose_baseline(ranking, override="a") == "a"


def test_rows_and_columns() -> None:
    rows = table().rows
    assert [r["name"] for r in rows] == ["f1", "LR 3", "rule"]
    base, model = rows[0], rows[1]
    assert base["auc"] == pytest.approx(delong(BASE, Y).auc)
    assert base["auc_ci"] == delong(BASE, Y).ci()
    assert model["tpr_at_target_fpr"] == tpr_at_fpr(confusion_curve(MODEL, Y, "upper"), 0.1)
    assert base["delta"] is None and base["p_auc"] is None
    assert "test" not in model


def test_paired_tests() -> None:
    model = table().rows[1]
    assert model["p_auc"] == pytest.approx(delong_paired(Y, MODEL, BASE).p)

    def tpr(s: np.ndarray, w: np.ndarray) -> float:
        return tpr_at_fpr(confusion_curve(s, Y, "upper", weights=w), 0.1)

    ref = paired_bootstrap(tpr, Y, MODEL, BASE, B=300, seed=1, purpose="compare_tpr")
    assert model["delta_tpr"] == pytest.approx(ref.delta) and model["p_tpr"] == ref.p
    assert model["delta_tpr_ci"] == ref.ci


def test_rule_rows_have_no_auc() -> None:
    rule = table().rows[2]
    assert rule["auc"] is None and rule["p_auc"] is None
    assert rule["tpr"] == pytest.approx(RULE[Y == 1].mean())
    assert rule["fpr"] == pytest.approx(RULE[Y == 0].mean())


def test_test_columns_only_after_logged_evaluation() -> None:
    t = compare(
        [
            Entry("f1", "baseline", scores=BASE),
            Entry("LR 3", "model", scores=MODEL, n_features=3, test={"tpr": 0.81}),
        ],
        Y,
        target_fpr=0.1,
        B=100,
        seed=1,
    )
    assert t.rows[1]["test"] == {"tpr": 0.81} and "test" not in t.rows[0]


def test_roc_overlay() -> None:
    t = table()
    assert set(t.roc) == {"f1", "LR 3"}
    fpr, tpr = t.roc["LR 3"]
    assert fpr[0] == 0.0 and tpr[-1] == 1.0


def test_spec_example_sentence() -> None:
    assert verdict(0.06, (0.02, 0.10), 3) == (
        "The 3-feature model catches 6 more true events per 100 at the same false-alarm rate "
        "(95% CI: 2 to 10)."
    )


def test_verdict_variants() -> None:
    assert verdict(0.004, (-0.03, 0.04), 2) == (
        "The 2-feature model shows no significant gain over the best single feature "
        "(95% CI: −3 to 4 true events per 100)."
    )
    assert "catches 4 fewer true events per 100" in verdict(-0.04, (-0.07, -0.01), 3)
    assert "catches 1 more true event per 100" in verdict(0.012, (0.002, 0.02), 1)


def test_d08_no_significant_gain() -> None:
    from ecw.core.criteria import CriterionSpec
    from ecw.core.models.fitted import fit_and_freeze
    from tests.unit.models.helpers import train_mask, xy

    X, y, names = xy("D08")
    tr = train_mask(len(y), 0.6, seed=7)
    fm = fit_and_freeze(
        "logistic", X[tr], y[tr], X[~tr], y[~tr], names, CriterionSpec("youden"), seed=1
    )
    t = compare(
        [
            Entry("f1", "baseline", scores=X[~tr, 0]),
            Entry("LR", "model", scores=fm.model.score(X[~tr]), n_features=2),
        ],
        y[~tr],
        target_fpr=0.1,
        B=500,
        seed=2,
    )
    assert t.verdict is not None and "no significant gain" in t.verdict
