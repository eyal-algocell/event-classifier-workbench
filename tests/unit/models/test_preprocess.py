"""M6-T01: standardization and imputation (REQ-8.2-01, 02)."""

from __future__ import annotations

import numpy as np
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler

from ecw.core.preprocess import Preprocessor

RNG = np.random.default_rng(0)
X = RNG.normal(3, 2, size=(300, 4))
X[RNG.random(X.shape) < 0.05] = np.nan
TRAIN = np.arange(300) < 200


def test_fit_uses_train_only() -> None:
    a = Preprocessor.fit(X[TRAIN], ["a", "b", "c", "d"])
    X2 = X.copy()
    X2[~TRAIN] = 999.0
    b = Preprocessor.fit(X2[TRAIN], ["a", "b", "c", "d"])
    assert np.array_equal(a.means, b.means) and np.array_equal(a.stds, b.stds)
    assert np.array_equal(a.medians, b.medians)


def test_impute_and_scale_vs_sklearn() -> None:
    p = Preprocessor.fit(X[TRAIN], ["a", "b", "c", "d"])
    imp = SimpleImputer(strategy="median").fit(X[TRAIN])
    sc = StandardScaler().fit(imp.transform(X[TRAIN]))
    expected = sc.transform(imp.transform(X))
    np.testing.assert_allclose(p.transform(X), expected, atol=1e-12)


def test_zero_variance_column() -> None:
    Xc = X.copy()
    Xc[:, 1] = 5.0
    p = Preprocessor.fit(Xc[TRAIN], ["a", "b", "c", "d"])
    assert p.stds[1] == 1.0 and "constant_in_train:b" in p.notes
    assert np.all(p.transform(Xc)[:, 1] == 0.0)


def test_impute_and_indicator() -> None:
    Xm = X.copy()
    Xm[:, 2] = np.where(np.arange(300) < 200, Xm[:, 2], np.nan)  # missing only outside Train
    p = Preprocessor.fit(Xm[TRAIN], ["a", "b", "c", "d"], missing_indicator=True)
    with_missing = [f for f, col in zip("abcd", Xm[TRAIN].T, strict=True) if np.isnan(col).any()]
    assert p.names[4:] == [f"{f}__missing" for f in with_missing]
    Z = p.transform(Xm)
    j = 4 + with_missing.index("a")
    assert set(np.unique(Z[:, j])) <= {0.0, 1.0}
    assert np.array_equal(Z[:, j] == 1.0, np.isnan(Xm[:, 0]))
