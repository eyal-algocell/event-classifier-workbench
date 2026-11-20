"""M2-T14: clustered Spearman correlation heatmap (REQ-4-16)."""

from __future__ import annotations

import math

import numpy as np
from scipy import stats

from ecw.core.dataset import HandlingChoices, prepare
from ecw.core.profile import correlation
from tests.unit.validate.helpers import table

RNG = np.random.default_rng(21)


def build(cols: dict[str, np.ndarray]):  # type: ignore[no-untyped-def]
    n = len(next(iter(cols.values())))
    cells = {k: ["" if np.isnan(v) else repr(float(v)) for v in a] for k, a in cols.items()}
    t, m = table(["1", "0"] * (n // 2), **cells)
    return prepare(t, m, HandlingChoices())


def test_matrix_vs_scipy_without_missing() -> None:
    n = 300
    a, b, c = RNG.normal(size=n), RNG.normal(size=n), RNG.normal(size=n)
    res = correlation(build({"a": a, "b": a + b, "c": c}))
    cols = {"a": a, "b": a + b, "c": c}
    mat = np.asarray(res["matrix"], dtype=float)
    for i, p in enumerate(res["order"]):
        for j, q in enumerate(res["order"]):
            expected = 1.0 if p == q else stats.spearmanr(cols[p], cols[q]).statistic
            assert math.isclose(mat[i, j], expected, abs_tol=1e-12), (p, q)


def test_matrix_with_missing_close_to_pairwise_complete() -> None:
    # Per-column ranks (ecw.core.correlate): within 0.01 of exact pairwise Spearman here.
    n = 300
    a, b, c = RNG.normal(size=n), RNG.normal(size=n), RNG.normal(size=n)
    b = a + b
    a[::7] = np.nan
    c[::11] = np.nan
    res = correlation(build({"a": a, "b": b, "c": c}))
    order, mat = res["order"], np.asarray(res["matrix"], dtype=float)
    cols = {"a": a, "b": b, "c": c}
    for i, p in enumerate(order):
        for j, q in enumerate(order):
            keep = ~np.isnan(cols[p]) & ~np.isnan(cols[q])
            expected = 1.0 if p == q else stats.spearmanr(cols[p][keep], cols[q][keep]).statistic
            assert math.isclose(mat[i, j], expected, abs_tol=0.01), (p, q)
    assert np.allclose(mat, mat.T) and np.allclose(np.diag(mat), 1.0)


def test_blocks_are_contiguous() -> None:
    n = 400
    base1, base2 = RNG.normal(size=n), RNG.normal(size=n)
    cols = {
        "a1": base1 + 0.1 * RNG.normal(size=n),
        "b1": base2 + 0.1 * RNG.normal(size=n),
        "a2": base1 + 0.1 * RNG.normal(size=n),
        "b2": base2 + 0.1 * RNG.normal(size=n),
        "a3": base1 + 0.1 * RNG.normal(size=n),
    }
    order = correlation(build(cols))["order"]
    assert sorted(order) == sorted(cols)
    pos = {name: i for i, name in enumerate(order)}
    a_pos = sorted(pos[k] for k in ("a1", "a2", "a3"))
    b_pos = sorted(pos[k] for k in ("b1", "b2"))
    assert a_pos == list(range(a_pos[0], a_pos[0] + 3))
    assert b_pos == list(range(b_pos[0], b_pos[0] + 2))


def test_constant_features_last_with_nan() -> None:
    n = 100
    res = correlation(
        build({"k": np.full(n, 2.0), "x": RNG.normal(size=n), "y": RNG.normal(size=n)})
    )
    assert res["order"][-1] == "k"
    mat = np.asarray(res["matrix"], dtype=float)
    assert np.isnan(mat[-1, :-1]).all() and mat[-1, -1] == 1.0
