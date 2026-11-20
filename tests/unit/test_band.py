"""M3-T11: band search (REQ-5.1-08, REQ-5.1-09, S7 single seed)."""

from __future__ import annotations

import numpy as np
import pytest

from ecw.core.band import MAX_EXACT_UNIQUE, N_QUANTILE_EDGES, band_candidates, band_front
from ecw.core.rules import BandRule
from tests.helpers.datasets import shipped_arrays


def bruteforce_front(x: np.ndarray, y: np.ndarray, mode: str) -> set[tuple[int, int]]:
    u = np.unique(x)
    edges = np.concatenate([[-np.inf], (u[:-1] + u[1:]) / 2, [np.inf]])
    pts = set()
    for i, a in enumerate(edges):
        for b in edges[i:]:
            p = BandRule(mode, a, b).predict(x)  # type: ignore[arg-type]
            pts.add((int((p & (y == 1)).sum()), int((p & (y == 0)).sum())))
    # upper Pareto front in (FPR, TPR): no other point with fp <= and tp >= (one strict)
    front = {
        (tp, fp)
        for tp, fp in pts
        if not any(t2 >= tp and f2 <= fp and (t2, f2) != (tp, fp) for t2, f2 in pts)
    }
    return front


@pytest.mark.parametrize("seed", range(30))
@pytest.mark.parametrize("mode", ["inside", "outside"])
def test_front_equals_bruteforce(seed: int, mode: str) -> None:
    rng = np.random.default_rng(seed)
    n = int(rng.integers(8, 40))
    y = rng.integers(0, 2, n).astype(np.int8)
    y[:2] = [0, 1]
    x = np.round(rng.normal(size=n) * (1 + y), 1)  # ties included
    f = band_front(x, y, mode)  # type: ignore[arg-type]
    got = set(zip(f.tp.tolist(), f.fp.tolist(), strict=True))
    assert got == bruteforce_front(x, y, mode)
    for a, b, tp, fp in zip(f.a, f.b, f.tp, f.fp, strict=True):
        p = BandRule(mode, a, b).predict(x)  # type: ignore[arg-type]
        assert (int((p & (y == 1)).sum()), int((p & (y == 0)).sum())) == (tp, fp)


def test_candidate_edges() -> None:
    x = np.arange(MAX_EXACT_UNIQUE, dtype=float)
    e = band_candidates(x)
    assert len(e) == MAX_EXACT_UNIQUE + 1  # all midpoints plus ±inf
    x2 = np.arange(MAX_EXACT_UNIQUE + 1, dtype=float)
    e2 = band_candidates(x2)
    assert len(e2) == N_QUANTILE_EDGES + 2
    assert e2[0] == -np.inf and e2[-1] == np.inf
    mids = (x2[:-1] + x2[1:]) / 2
    assert np.isin(e2[1:-1], mids).all()  # every candidate is a midpoint: ties never split


def test_front_shape() -> None:
    rng = np.random.default_rng(3)
    y = rng.integers(0, 2, 300).astype(np.int8)
    x = rng.normal(size=300) * np.where(y == 1, 0.5, 2.0)
    f = band_front(x, y, "inside")
    fpr, tpr = f.fp / f.N, f.tp / f.P
    assert np.all(np.diff(fpr) > 0) and np.all(np.diff(tpr) > 0)  # front points: strict
    rf, rt = f.roc()  # closed curve for plotting and area
    assert (rf[0], rt[0]) == (0.0, 0.0) and (rf[-1], rt[-1]) == (1.0, 1.0)
    assert np.all(np.diff(rf) >= 0) and np.all(np.diff(rt) >= 0)


def test_d04_single_seed_sanity() -> None:
    feats, y, truth = shipped_arrays("D04")
    x = feats["road_angle_deg"]
    f = band_front(x, y, "inside")
    j = f.tp / f.P - f.fp / f.N
    k = int(np.argmax(j))
    assert abs(f.a[k] + 0.860) < 0.25 and abs(f.b[k] - 0.860) < 0.25
    assert abs(j[k] - 0.582) < 0.05
