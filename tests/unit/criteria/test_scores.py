"""M3-T15: target precision, max Fβ, max MCC (REQ-5.3-05, 06, 09)."""

from __future__ import annotations

import numpy as np
import pytest
from sklearn.metrics import fbeta_score, matthews_corrcoef

from ecw.core.criteria import ConfusionPoints, CriterionSpec, choose
from ecw.core.roc import confusion_curve

RNG = np.random.default_rng(5)
Y = RNG.integers(0, 2, 300).astype(np.int8)
X = RNG.normal(size=300) + 1.2 * Y
CURVE = confusion_curve(X, Y, "upper")
P = ConfusionPoints.from_curve(CURVE)


def test_target_precision() -> None:
    ch = choose(P, CriterionSpec("target_precision", {"p": 0.9}))
    called = P.tp + P.fp
    prec = np.where(called > 0, P.tp / np.maximum(called, 1), np.nan)
    ok = prec >= 0.9
    assert ok[ch.index] and P.tp[ch.index] == P.tp[ok].max()


def test_target_precision_at_deployment_prevalence() -> None:
    pi = 0.01
    ch = choose(P, CriterionSpec("target_precision", {"p": 0.2, "prevalence": pi}))
    with np.errstate(invalid="ignore", divide="ignore"):
        prec = pi * P.tpr / (pi * P.tpr + (1 - pi) * P.fpr)
    ok = prec >= 0.2
    assert ok[ch.index] and P.tpr[ch.index] == P.tpr[ok].max()


def test_unreachable_precision() -> None:
    ch = choose(P, CriterionSpec("target_precision", {"p": 1.01}))
    assert ch.feasible is False and ch.nearest_achievable is not None
    called = P.tp + P.fp
    prec = np.where(called > 0, P.tp / np.maximum(called, 1), -1)
    nontrivial = (P.tp > 0) & ~((P.tp == P.P) & (P.fp == P.N))
    assert prec[ch.nearest_achievable] == prec[nontrivial].max()


@pytest.mark.parametrize("beta", [0.5, 1.0, 2.0])
def test_fbeta(beta: float) -> None:
    ch = choose(P, CriterionSpec("max_fbeta", {"beta": beta}))
    scores = [fbeta_score(Y, X >= t, beta=beta, zero_division=0) for t in CURVE.thresholds]
    assert abs(ch.value - max(scores)) < 1e-12
    assert abs(scores[ch.index] - max(scores)) < 1e-12


def test_mcc() -> None:
    ch = choose(P, CriterionSpec("max_mcc"))
    scores = [matthews_corrcoef(Y, X >= t) for t in CURVE.thresholds[1:-1]]
    assert abs(ch.value - max(scores)) < 1e-12
