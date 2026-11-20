"""M1-T06: D06 weak_features_combine, D07 suppressor, D08 redundant_pair (spec §12.2)."""

from __future__ import annotations

import numpy as np
import pytest

from ecw.synth import generate
from tests.unit.synth.helpers import by_class, mean_ok

TOL = 5e-4


def _unit(v: list[float]) -> np.ndarray:
    a = np.asarray(v, dtype=float)
    return a / np.linalg.norm(a)


def test_d06() -> None:
    ds = generate("D06")
    assert ds.frame.shape == (5000, 4)
    t = ds.truth
    assert [f["auc"] for f in t["features"].values()] == pytest.approx([0.760] * 3, abs=TOL)
    assert t["combined"]["best_pair_auc"] == pytest.approx(0.841, abs=TOL)
    assert t["combined"]["auc"] == pytest.approx(0.890, abs=TOL)
    assert t["combined"]["direction"] == pytest.approx(_unit([1, 1, 1]), abs=1e-12)
    # Independent within each class (pooled, the shared mean shift correlates them at 0.2).
    for label in (0, 1):
        part = ds.frame[ds.frame.label == label][["f1", "f2", "f3"]].to_numpy()
        corr = np.corrcoef(part, rowvar=False)[np.triu_indices(3, 1)]
        assert np.all(np.abs(corr) < 4 / np.sqrt(len(part)))


def test_d07() -> None:
    ds = generate("D07")
    t = ds.truth
    assert [f["auc"] for f in t["features"].values()] == pytest.approx([0.760, 0.500], abs=TOL)
    assert t["combined"]["auc"] == pytest.approx(0.881, abs=TOL)
    assert t["combined"]["direction"] == pytest.approx(_unit([1, -0.8]), abs=1e-12)
    for label in (0, 1):
        part = ds.frame[ds.frame.label == label]
        r = np.corrcoef(part.f1, part.f2)[0, 1]
        se = (1 - 0.8**2) / np.sqrt(len(part))
        assert abs(r - 0.8) <= 4 * se
    pos, _ = by_class(ds.frame, "f2")
    assert mean_ok(pos, 0.0, 1.0)


def test_d08() -> None:
    ds = generate("D08")
    t = ds.truth
    assert t["features"]["f1"]["auc"] == pytest.approx(0.856, abs=TOL)
    assert t["combined"]["auc"] == pytest.approx(0.856, abs=TOL)
    assert t["combined"]["auc"] == t["features"]["f1"]["auc"]
    assert {"rule": "V12", "pair": ["f1", "f2"]} in t["expected"]["findings"]
    assert "V12" in t["expected"]["warnings"]
    assert np.corrcoef(ds.frame.f1, ds.frame.f2)[0, 1] > 0.95
