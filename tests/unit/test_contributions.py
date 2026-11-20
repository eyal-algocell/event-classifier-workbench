"""M7-T02: per-event contributions (REQ-9.3-04). Expected values worked out by hand."""

from __future__ import annotations

import numpy as np
import pytest

from ecw.core.criteria import CriterionSpec
from ecw.core.deploy import LinearModel, Term
from ecw.core.errors import contribution_baseline, contributions
from ecw.core.models.fitted import fit_and_freeze
from ecw.core.preprocess import Transform
from ecw.core.rule_model import Condition, RuleModel
from ecw.core.rules import ThresholdRule
from tests.unit.models.helpers import train_mask, xy

NAMES = ["a", "b"]
MODEL = LinearModel(
    ("a", "b"),
    {"a": Transform.identity(), "b": Transform.identity()},
    {"a": 0.5, "b": 1.0},  # imputation values
    (
        Term("linear", ("a",), 2.0),
        Term("linear", ("b",), -1.0),
        Term("product", ("a", "b"), 0.5),
        Term("missing", ("b",), 0.3),
    ),
    1.0,
    0.0,
)
# Train, after imputation: a = [0, 1, 2, 0.5] → mean 0.875; b = [1, 3, 1.0, 2] → mean 1.75
X_TRAIN = np.array([[0, 1], [1, 3], [2, np.nan], [np.nan, 2]], dtype=float)


def _by_term(c: list[dict]) -> dict[str, dict]:
    return {d["term"]: d for d in c}


def test_baseline_is_train_mean_after_imputation() -> None:
    assert contribution_baseline(MODEL, X_TRAIN, NAMES) == pytest.approx({"a": 0.875, "b": 1.75})


def test_sum_to_score() -> None:
    base = contribution_baseline(MODEL, X_TRAIN, NAMES)
    c = _by_term(contributions(MODEL, np.array([2.0, 3.0]), NAMES, base) or [])
    assert c["a"]["value"] == pytest.approx(2.0 * (2 - 0.875))
    assert c["b"]["value"] == pytest.approx(-1.0 * (3 - 1.75))
    assert c["a*b"]["value"] == pytest.approx(0.5 * (6 - 0.875 * 1.75))  # own bar
    assert c["b__missing"]["value"] == 0.0
    total = sum(d["value"] for d in c.values())
    # score(2, 3) = 1 + 4 − 3 + 3 = 5; score(μ) = 1 + 1.75 − 1.75 + 0.765625
    assert total == pytest.approx(5 - 1.765625, abs=1e-12)


def test_imputed_values_contribute_zero_and_are_marked() -> None:
    base = contribution_baseline(MODEL, X_TRAIN, NAMES)
    c = _by_term(contributions(MODEL, np.array([2.0, np.nan]), NAMES, base) or [])
    assert c["b"]["value"] == 0.0 and c["b"]["imputed"] is True
    assert c["b__missing"]["value"] == 0.0 and c["b__missing"]["imputed"] is True
    assert c["a"]["imputed"] is False
    assert c["a*b"]["value"] == pytest.approx(0.5 * (2 * 1.0 - 0.875 * 1.0))


def test_nonlinear_models_return_none() -> None:
    base: dict[str, float] = {}
    assert contributions(ThresholdRule("upper", 1.0), np.array([1.0, 2.0]), NAMES, base) is None
    rm = RuleModel([[Condition("a", ">", 0.0)]], ("a", "b"))
    assert contributions(rm, np.array([1.0, 2.0]), NAMES, base) is None


def test_fitted_model_sum_matches_its_own_score_difference() -> None:
    """On a fitted model with transforms and squares the bars sum to score − score(ref),
    with ref the row with each present feature set to its Train mean (original units are
    inverted through the transform only for identity transforms, so compare in u)."""
    X, Y, names = xy("D07")
    tr = train_mask(len(Y), 0.6, seed=3)
    fm = fit_and_freeze(
        "logistic",
        X[tr],
        Y[tr],
        X[~tr],
        Y[~tr],
        names,
        CriterionSpec("youden"),
        seed=0,
        settings={"C": 1.0},
        pre_opts={"pairs": "all", "squares": True},
    )
    base = contribution_baseline(fm.model, X[tr], names)
    ref = np.array([[base[f] for f in names]])  # identity transforms: u = x
    s_ref = float(fm.model.score(ref)[0])
    for row in X[~tr][:50]:
        c = contributions(fm.model, row, names, base)
        assert c is not None
        assert sum(d["value"] for d in c) == pytest.approx(
            float(fm.model.score(row[None, :])[0]) - s_ref, abs=1e-9
        )
