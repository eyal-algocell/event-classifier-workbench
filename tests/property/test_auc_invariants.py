"""M3-T03: P1–P4, P7 for AUC and curve metrics (spec §14.3)."""

from __future__ import annotations

import numpy as np
from hypothesis import assume, given
from hypothesis import strategies as st

from ecw.core.roc import auc, average_precision, confusion_curve, partial_auc, roc_points
from tests.helpers.datasets import labeled_feature


def _auc(x: np.ndarray, y: np.ndarray) -> float:
    return auc(confusion_curve(x, y, "upper"))


@given(labeled_feature(), st.sampled_from(["exp", "cube", "affine", "piecewise"]))
def test_p1_monotone_transform(data: tuple[np.ndarray, np.ndarray], kind: str) -> None:
    x, y = data
    x = np.clip(x, -50, 50)  # keep exp finite and strictly increasing
    if kind == "exp":
        gx = np.exp(x / 10)
    elif kind == "cube":
        gx = x**3
    elif kind == "affine":
        gx = 2 * x + 1
    else:
        gx = np.where(x < 0, x * 0.5, x * 3.0)
    # P1 is about strictly increasing maps; in floating point a map can merge two close
    # values (exp(1e-39) == exp(0)), which makes it non-strict, so skip those draws.
    assume(len(np.unique(gx)) == len(np.unique(x)))
    assert abs(_auc(gx, y) - _auc(x, y)) <= 1e-12


@given(labeled_feature())
def test_p2_swap_negate(data: tuple[np.ndarray, np.ndarray]) -> None:
    x, y = data
    a = _auc(x, y)
    assert abs(_auc(x, (1 - y).astype(np.int8)) - (1 - a)) <= 1e-12
    assert abs(_auc(-x, y) - (1 - a)) <= 1e-12


@given(labeled_feature(), st.randoms(use_true_random=False))
def test_p3_row_order(data: tuple[np.ndarray, np.ndarray], rnd: object) -> None:
    x, y = data
    perm = np.array(sorted(range(len(x)), key=lambda _: rnd.random()))  # type: ignore[attr-defined]
    c1, c2 = confusion_curve(x, y, "upper"), confusion_curve(x[perm], y[perm], "upper")
    assert np.array_equal(c1.tp, c2.tp) and np.array_equal(c1.fp, c2.fp)
    assert auc(c1) == auc(c2)
    assert partial_auc(c1).raw == partial_auc(c2).raw
    assert average_precision(c1) == average_precision(c2)


@given(labeled_feature(max_size=100))
def test_p4_duplicate_rows(data: tuple[np.ndarray, np.ndarray]) -> None:
    x, y = data
    c1 = confusion_curve(x, y, "upper")
    c2 = confusion_curve(np.concatenate([x, x]), np.concatenate([y, y]), "upper")
    assert np.array_equal(c2.tp, 2 * c1.tp) and np.array_equal(c2.fp, 2 * c1.fp)
    assert (c2.P, c2.N) == (2 * c1.P, 2 * c1.N)
    assert abs(auc(c2) - auc(c1)) <= 1e-12
    assert np.allclose(c2.tpr, c1.tpr) and np.allclose(c2.fpr, c1.fpr)


@given(labeled_feature())
def test_p7_endpoints(data: tuple[np.ndarray, np.ndarray]) -> None:
    x, y = data
    for d in ("upper", "lower"):
        fpr, tpr = roc_points(confusion_curve(x, y, d))  # type: ignore[arg-type]
        assert (fpr[0], tpr[0]) == (0.0, 0.0) and (fpr[-1], tpr[-1]) == (1.0, 1.0)
        assert 0.0 <= auc(confusion_curve(x, y, d)) <= 1.0  # type: ignore[arg-type]
