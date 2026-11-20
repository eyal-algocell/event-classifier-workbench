"""M6-T03: interaction and square terms (REQ-8.2-04, REQ-8.1-05)."""

from __future__ import annotations

import numpy as np
from sklearn.preprocessing import PolynomialFeatures

from ecw.core.preprocess import Preprocessor

RNG = np.random.default_rng(2)
X = RNG.normal(size=(200, 4))


def test_generated_after_standardization() -> None:
    p = Preprocessor.fit(X, ["a", "b", "c", "d"], pairs="all", squares=True)
    Z = p.transform(X)
    base = p.standardize_only(X)
    poly = PolynomialFeatures(degree=2, include_bias=False).fit(base)
    ref = dict(
        zip(poly.get_feature_names_out(["a", "b", "c", "d"]), poly.transform(base).T, strict=True)
    )
    for name, col in zip(p.names, Z.T, strict=True):
        key = name.replace("*", " ").replace("^2", "^2")
        assert np.allclose(col, ref[key]), name


def test_terms_vs_polynomial_features() -> None:
    p = Preprocessor.fit(X, ["a", "b", "c", "d"], pairs="all")
    assert p.names[4:] == ["a*b", "a*c", "a*d", "b*c", "b*d", "c*d"]
    one = Preprocessor.fit(X, ["a", "b", "c", "d"], pairs=[("a", "b")])
    assert one.names[4:] == ["a*b"]
    sq = Preprocessor.fit(X, ["a", "b"] + ["c", "d"], squares=True)
    assert sq.names[4:] == ["a^2", "b^2", "c^2", "d^2"]
