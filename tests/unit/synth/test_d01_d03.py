"""M1-T03: D01 clean_separable, D02 gaussian_ladder, D03 inverted_direction (spec §12.2)."""

from __future__ import annotations

import numpy as np
import pytest

from ecw.synth import generate

TOL = 5e-4
D02_DPRIMES = [0.0, 0.5, 1.0, 1.5, 2.0, 3.0]
D02_AUCS = [0.500, 0.638, 0.760, 0.856, 0.921, 0.983]  # spec §12.2


def _class_mean_ok(x: np.ndarray, mu: float, sd: float) -> bool:
    return abs(float(x.mean()) - mu) <= 4 * sd / np.sqrt(len(x))


def test_d01() -> None:
    ds = generate("D01")
    f = ds.frame
    assert f.shape == (2000, 3) and ds.label_column == "label"
    assert int(f["label"].sum()) == 1000
    t = ds.truth["features"]
    assert t["f1"]["auc"] == pytest.approx(0.998, abs=TOL)
    assert t["f1"]["threshold"] == 2.0 and t["f1"]["direction"] == "upper"
    assert t["f2"]["auc"] == 0.5
    pos, neg = f.loc[f.label == 1, "f1"].to_numpy(), f.loc[f.label == 0, "f1"].to_numpy()
    assert _class_mean_ok(pos, 4.0, 1.0) and _class_mean_ok(neg, 0.0, 1.0)


def test_d02() -> None:
    ds = generate("D02")
    f = ds.frame
    assert f.shape == (5000, 7) and int(f["label"].sum()) == 2500
    feats = ds.truth["features"]
    assert list(feats) == ["f_d00", "f_d05", "f_d10", "f_d15", "f_d20", "f_d30"]
    for (name, info), d, auc in zip(feats.items(), D02_DPRIMES, D02_AUCS, strict=True):
        assert info["d_prime"] == d
        assert info["auc"] == pytest.approx(auc, abs=TOL)
        assert info["threshold"] == d / 2
        pos = f.loc[f.label == 1, name].to_numpy()
        assert _class_mean_ok(pos, d, 1.0)
        assert float(pos.std(ddof=1)) == pytest.approx(1.0, abs=4 * np.sqrt(2 / len(pos)))


def test_d03() -> None:
    ds = generate("D03")
    f = ds.frame
    assert f.shape == (3000, 2) and int(f["label"].sum()) == 1500
    t = ds.truth["features"]["f1"]
    assert t["direction"] == "lower"
    assert t["auc"] == pytest.approx(0.856, abs=TOL)
    assert t["threshold"] == -0.75
    assert _class_mean_ok(f.loc[f.label == 1, "f1"].to_numpy(), -1.5, 1.0)
