"""M6-T06: the raw-unit expansion of interactions reproduces the standardized score."""

from __future__ import annotations

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from ecw.core.deploy import to_deployable
from ecw.core.preprocess import Preprocessor


@settings(max_examples=60)
@given(st.integers(0, 2**31), st.integers(2, 5), st.booleans(), st.booleans())
def test_expansion(seed: int, k: int, pairs: bool, squares: bool) -> None:
    rng = np.random.default_rng(seed)
    X = rng.normal(rng.normal(size=k) * 5, rng.uniform(0.1, 10, k), size=(80, k))
    X[rng.random(X.shape) < 0.05] = np.nan
    pre = Preprocessor.fit(
        X, [f"f{i}" for i in range(k)], pairs="all" if pairs else None, squares=squares
    )
    Z = pre.transform(X)
    w = rng.normal(size=Z.shape[1])
    b = float(rng.normal())
    m = to_deployable(pre, w, b)
    ref = Z @ w + b
    assert np.allclose(m.score(X), ref, rtol=1e-9, atol=1e-9 * max(1.0, float(np.abs(ref).max())))
