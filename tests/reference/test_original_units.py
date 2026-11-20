"""M6-T06: deployable form in original units (REQ-8.5-01, R8)."""

from __future__ import annotations

import numpy as np
import pytest
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import PolynomialFeatures, StandardScaler

from ecw.core.deploy import LinearModel, to_deployable
from ecw.core.models.lda import fit_lda
from ecw.core.models.logistic import fit_logistic
from ecw.core.preprocess import Preprocessor
from tests.unit.models.helpers import xy

X, Y, NAMES = xy("D17", n=10_000)
COLS = [0, 1, 2, 3, 4]
XS, NS = X[:, COLS], [NAMES[i] for i in COLS]


def sklearn_scores(kind: str, pairs: bool, log_first: bool) -> tuple[np.ndarray, LinearModel]:
    Xin = XS.copy()
    if log_first:
        Xin[:, 0] = np.log(Xin[:, 0] - np.nanmin(Xin[:, 0]) + 1.0)
    imp = SimpleImputer(strategy="median").fit(Xin)
    sc = StandardScaler().fit(imp.transform(Xin))
    Z = sc.transform(imp.transform(Xin))
    if pairs:
        Z = PolynomialFeatures(degree=2, include_bias=False).fit_transform(Z)
    model = (
        LogisticRegression(C=1.0, tol=1e-10, max_iter=100_000)
        if kind == "lr"
        else LinearDiscriminantAnalysis(solver="lsqr", shrinkage="auto")
    ).fit(Z, Y)
    ref = model.decision_function(Z)

    transforms = {NS[0]: ("log", {"c": float(1.0 - np.nanmin(XS[:, 0]))})} if log_first else None
    pre = Preprocessor.fit(
        XS, NS, transforms=transforms, pairs="all" if pairs else None, squares=pairs
    )
    Zo = pre.transform(XS)
    fit = (
        fit_logistic(Zo, Y, C=1.0, l1_ratio=0.0, seed=0)
        if kind == "lr"
        else fit_lda(Zo, Y, shrinkage="auto")
    )
    return ref, to_deployable(pre, fit.coef, fit.intercept)


@pytest.mark.parametrize("kind", ["lr", "lda"])
@pytest.mark.parametrize(("pairs", "log_first"), [(False, False), (True, False), (False, True)])
def test_r8_scores_vs_pipeline(kind: str, pairs: bool, log_first: bool) -> None:
    ref, model = sklearn_scores(kind, pairs, log_first)
    np.testing.assert_allclose(model.score(XS), ref, rtol=1e-9, atol=1e-9)


def test_plain_linear_hand_example() -> None:
    X = np.array([[10.0, -2.0]])
    pre = Preprocessor(
        ("a", "b"),
        (),
        np.array([10.0, -2.0]),
        np.array([10.0, -2.0]),
        np.array([2.0, 0.5]),
        (),
        (),
        False,
    )
    pre = Preprocessor(
        ("a", "b"),
        tuple(_identity() for _ in range(2)),
        pre.medians,
        pre.means,
        pre.stds,
        (),
        (),
        False,
    )
    m = to_deployable(pre, np.array([1.0, 3.0]), 0.5)
    lin = {t.features: t.coef for t in m.terms}
    assert lin[("a",)] == 0.5 and lin[("b",)] == 6.0
    assert m.intercept == pytest.approx(0.5 - 5.0 + 12.0)
    assert m.score(X)[0] == pytest.approx(0.5)  # at the means the score is the intercept b


def _identity():  # type: ignore[no-untyped-def]
    from ecw.core.preprocess import Transform

    return Transform.identity()


def test_missing_indicator_and_imputation_are_part_of_the_model() -> None:
    Xm = XS.copy()
    Xm[::7, 1] = np.nan
    pre = Preprocessor.fit(Xm, NS, missing_indicator=True)
    Z = pre.transform(Xm)
    fit = fit_logistic(Z, Y, C=1.0, l1_ratio=0.0, seed=0)
    m = to_deployable(pre, fit.coef, fit.intercept)
    assert any(t.kind == "missing" for t in m.terms)
    assert m.medians[NS[1]] == pytest.approx(pre.medians[1])
    np.testing.assert_allclose(m.score(Xm), Z @ fit.coef + fit.intercept, rtol=1e-9, atol=1e-9)
