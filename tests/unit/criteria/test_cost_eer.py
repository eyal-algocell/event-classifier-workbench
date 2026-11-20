"""M3-T16: minimum expected cost, equal error rate (REQ-5.3-07, 08)."""

from __future__ import annotations

import numpy as np
import pytest
from scipy import stats

from ecw.core.criteria import ConfusionPoints, CriterionSpec, choose
from ecw.core.roc import confusion_curve

RNG = np.random.default_rng(8)
Y = RNG.integers(0, 2, 400).astype(np.int8)
X = RNG.normal(size=400) + Y
P = ConfusionPoints.from_curve(confusion_curve(X, Y, "upper"))


def test_cost() -> None:
    ch = choose(P, CriterionSpec("min_cost", {"c_fp": 1.0, "c_fn": 5.0}))
    cost = 1.0 * P.fp + 5.0 * (P.P - P.tp)
    assert cost[ch.index] == cost.min()


def test_equal_costs_maximize_accuracy() -> None:
    ch = choose(P, CriterionSpec("min_cost", {"c_fp": 2.0, "c_fn": 2.0}))
    acc = (P.tp + P.N - P.fp) / (P.P + P.N)
    assert acc[ch.index] == acc.max()


def test_cost_at_deployment_prevalence() -> None:
    pi = 0.05
    ch = choose(P, CriterionSpec("min_cost", {"c_fp": 1.0, "c_fn": 20.0, "prevalence": pi}))
    cost = 1.0 * (1 - pi) * P.fpr + 20.0 * pi * (1 - P.tpr)
    assert cost[ch.index] == pytest.approx(cost.min(), abs=1e-15)
    data_pi = P.P / (P.P + P.N)
    a = choose(P, CriterionSpec("min_cost", {"c_fp": 1.0, "c_fn": 3.0, "prevalence": data_pi}))
    b = choose(P, CriterionSpec("min_cost", {"c_fp": 1.0, "c_fn": 3.0}))
    assert a.index == b.index


@pytest.mark.parametrize("bad", [{"c_fp": 0.0, "c_fn": 1.0}, {"c_fp": 1.0, "c_fn": -1.0}])
def test_costs_must_be_positive(bad: dict) -> None:  # type: ignore[type-arg]
    with pytest.raises(ValueError, match="cost"):
        choose(P, CriterionSpec("min_cost", bad))


def test_eer() -> None:
    ch = choose(P, CriterionSpec("eer"))
    gap = np.abs(P.fpr - (1 - P.tpr))
    assert gap[ch.index] == gap.min()


def test_eer_on_analytic_gaussians() -> None:
    rng = np.random.default_rng(9)
    y = np.repeat([0, 1], 10_000).astype(np.int8)
    x = rng.normal(size=20_000) + 2.0 * y
    p = ConfusionPoints.from_curve(confusion_curve(x, y, "upper"))
    ch = choose(p, CriterionSpec("eer"))
    assert abs(p.fpr[ch.index] - stats.norm.sf(1.0)) < 0.02
