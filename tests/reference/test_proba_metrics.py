"""M6-T22: log loss and Brier score (REQ-6.3-17)."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import brier_score_loss, log_loss

from ecw.core.criteria import CriterionSpec
from ecw.core.metrics import probability_metrics
from ecw.core.models.fitted import fit_and_freeze
from tests.unit.models.helpers import train_mask, xy


def test_vs_sklearn() -> None:
    X, y, names = xy("D06")
    tr = train_mask(len(y), 0.6, seed=9)
    fm = fit_and_freeze(
        "logistic", X[tr], y[tr], X[~tr], y[~tr], names, CriterionSpec("youden"), seed=1
    )
    p = 1 / (1 + np.exp(-fm.model.score(X[~tr])))
    m = probability_metrics(p, y[~tr])
    assert abs(m["log_loss"] - log_loss(y[~tr], p)) <= 1e-12
    assert abs(m["brier"] - brier_score_loss(y[~tr], p)) <= 1e-12


def test_clipping() -> None:
    m = probability_metrics(np.array([0.0, 1.0]), np.array([1, 0], dtype=np.int8))
    assert np.isfinite(m["log_loss"]) and m["log_loss"] > 30


def test_not_applicable_for_rules() -> None:
    assert probability_metrics(None, np.array([0, 1], dtype=np.int8)) == {
        "log_loss": None,
        "brier": None,
        "note": "not applicable: the model gives no probabilities",
    }
