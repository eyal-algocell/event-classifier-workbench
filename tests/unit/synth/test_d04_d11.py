"""M1-T04: D04 band_feature, D11 unequal_variance (spec §12.2)."""

from __future__ import annotations

import numpy as np
import pytest
from scipy import stats

from ecw.synth import generate
from tests.unit.synth.helpers import by_class, mean_ok, sd_ok

TOL = 5e-4


def test_d04() -> None:
    ds = generate("D04")
    assert ds.frame.shape == (4000, 2) and int(ds.frame.label.sum()) == 2000
    t = ds.truth["features"]["road_angle_deg"]
    assert t["direction"] == "band_inside"
    assert t["band"] == pytest.approx([-0.860, 0.860], abs=TOL)
    assert (t["tpr"], t["fpr"], t["j"]) == pytest.approx((0.915, 0.333, 0.582), abs=TOL)
    assert t["single_threshold_auc"] == 0.5
    pos, neg = by_class(ds.frame, "road_angle_deg")
    assert mean_ok(pos, 0, 0.5) and mean_ok(neg, 0, 2.0)
    assert sd_ok(pos, 0.5) and sd_ok(neg, 2.0)


def test_d11() -> None:
    ds = generate("D11")
    assert ds.frame.shape == (4000, 2) and int(ds.frame.label.sum()) == 2000
    t = ds.truth["features"]["f1"]
    assert (t["binormal_a"], t["binormal_b"]) == (0.5, 0.5)
    assert t["auc"] == pytest.approx(0.673, abs=TOL)
    roc = np.array(t["analytical_roc"])
    assert roc.shape == (101, 2)
    fpr = np.linspace(0, 1, 101)
    assert roc[:, 0] == pytest.approx(fpr)
    # TPR at threshold t: pos N(1, 2^2) above t, with t = Phi^-1(1 - FPR) for neg N(0, 1).
    inner = fpr[1:-1]
    expected = stats.norm.sf(stats.norm.isf(inner), loc=1.0, scale=2.0)
    assert roc[1:-1, 1] == pytest.approx(expected, abs=1e-12)
    assert (roc[0, 1], roc[-1, 1]) == (0.0, 1.0)
    out = t["best_outside_band"]
    assert out["j"] > t["best_single_j"]
    pos, neg = by_class(ds.frame, "f1")
    assert mean_ok(pos, 1, 2) and sd_ok(pos, 2) and mean_ok(neg, 0, 1) and sd_ok(neg, 1)
