"""M6-T16: coefficient rounding (REQ-8.5-02, E14)."""

from __future__ import annotations

import pytest

from ecw.core.criteria import CriterionSpec
from ecw.core.deploy import round_model, round_sig
from ecw.core.export import export_definition
from ecw.core.models.fitted import fit_and_freeze
from tests.unit.models.helpers import train_mask, xy


@pytest.mark.parametrize(
    ("v", "k", "out"),
    [
        (0.012345, 3, 0.0123),
        (-98765, 1, -100000.0),
        (0.0, 3, 0.0),
        (2.5, 1, 3.0),
        (1234.5, 3, 1230.0),
    ],
)
def test_round_sig(v: float, k: int, out: float) -> None:
    assert round_sig(v, k) == out


def _model():  # type: ignore[no-untyped-def]
    X, y, names = xy("D06")
    tr = train_mask(len(y), 0.6, seed=5)
    fm = fit_and_freeze(
        "logistic", X[tr], y[tr], X[~tr], y[~tr], names, CriterionSpec("youden"), seed=1
    )
    return fm, X[~tr], y[~tr]


def test_default_and_grid() -> None:
    fm, Xv, yv = _model()
    r3 = round_model(fm.model, Xv, yv)
    # independent oracle: Python's own 3-significant-digit formatting
    assert all(t.coef == float(f"{t.coef:.3g}") for t in r3.model.terms if t.coef)
    rg = round_model(fm.model, Xv, yv, grid=2**-8)
    assert all(abs(t.coef * 256 - round(t.coef * 256)) < 1e-12 for t in rg.model.terms)


def test_e14_one_digit() -> None:
    fm, Xv, yv = _model()
    r = round_model(fm.model, Xv, yv, digits=1)
    assert set(r.changes) == {"auc", "tpr", "fpr", "youden_j"}
    assert any(abs(c["delta"]) > 0 for c in r.changes.values())
    d = export_definition(r.model, criterion=fm.criterion, seed=1)
    coefs = [t["coef"] for t in d["model"]["terms"]]
    assert coefs == [t.coef for t in r.model.terms]
    assert all(c == round_sig(c, 1) for c in coefs if c)


def test_threshold_crossing_is_reported() -> None:
    """Hand-built: 1.04·x ≥ 1 rounds to 1·x ≥ 1, so x = 0.97 (1.0088 → 0.97) flips."""
    import numpy as np

    from ecw.core.deploy import LinearModel, Term
    from ecw.core.preprocess import Transform

    m = LinearModel(
        ("x",), {"x": Transform.identity()}, {"x": 0.0}, (Term("linear", ("x",), 1.04),), 0.0, 1.0
    )
    yv = np.array([1, 1, 0], dtype=np.int8)
    flips = round_model(m, np.array([[0.97], [2.0], [0.5]]), yv, digits=1)
    assert flips.threshold_crossed is True
    stays = round_model(m, np.array([[1.2], [2.0], [0.5]]), yv, digits=1)
    assert stays.threshold_crossed is False
