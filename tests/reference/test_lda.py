"""M6-T05: LDA vs scikit-learn (REQ-8.1-02, R7)."""

from __future__ import annotations

import numpy as np
import pytest
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis

from ecw.core.models.lda import fit_lda
from ecw.core.preprocess import Preprocessor
from tests.unit.models.helpers import xy


@pytest.mark.parametrize("dataset_id", ["D06", "D07", "D17"])
@pytest.mark.parametrize("shrinkage", ["auto", 0.0, 0.3])
def test_r7_lda_vs_sklearn(dataset_id: str, shrinkage: object) -> None:
    X, y, names = xy(dataset_id)
    keep = ~np.isnan(X).any(axis=1)
    X, y = X[keep], y[keep]
    pre = Preprocessor.fit(X, names)
    Z = pre.transform(X)
    fit = fit_lda(Z, y, shrinkage=shrinkage)  # type: ignore[arg-type]
    ref = LinearDiscriminantAnalysis(solver="lsqr", shrinkage=shrinkage).fit(Z, y)
    np.testing.assert_allclose(fit.coef, ref.coef_[0], rtol=1e-6, atol=1e-9)
    assert abs(fit.intercept - ref.intercept_[0]) <= 1e-6 * max(1, abs(ref.intercept_[0]))
    np.testing.assert_allclose(fit.decision(Z), ref.decision_function(Z), rtol=1e-9, atol=1e-9)


def test_d07_direction() -> None:
    X, y, names = xy("D07")
    pre = Preprocessor.fit(X, names)
    fit = fit_lda(pre.transform(X), y, shrinkage=0.0)
    w = fit.coef / pre.stds  # raw units
    target = np.array([1.0, -0.8]) / np.linalg.norm([1.0, -0.8])
    assert float(w @ target / np.linalg.norm(w)) >= 0.98
