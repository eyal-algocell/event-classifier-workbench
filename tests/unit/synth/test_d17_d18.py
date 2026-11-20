"""M1-T10: D17 adas_like_mix and D18 large_perf (spec §12.2)."""

from __future__ import annotations

import collections
import math
import re

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from ecw.synth import generate
from tests.unit.synth.helpers import mean_ok

TOL = 5e-4


@pytest.fixture(scope="module")
def d17() -> tuple[pd.DataFrame, dict]:  # type: ignore[type-arg]
    ds = generate("D17")
    return ds.frame, ds.truth


def test_shape_and_prevalence(d17: tuple[pd.DataFrame, dict]) -> None:  # type: ignore[type-arg]
    frame, _ = d17
    assert frame.shape == (8000, 41)
    assert int(frame.label.sum()) == 1200


def test_feature_mix_matches_spec(d17: tuple[pd.DataFrame, dict]) -> None:  # type: ignore[type-arg]
    feats = d17[1]["features"]
    kinds = collections.Counter(f["kind"] for f in feats.values())
    assert kinds == {
        "informative": 5,
        "inverted": 1,
        "band": 1,
        "redundant": 2,
        "suppressor": 2,
        "noise": 29,
    }
    dprimes = sorted(f["d_prime"] for f in feats.values() if f["kind"] == "informative")
    assert dprimes == [0.5, 1.0, 1.5, 2.0, 2.5]


def test_names_have_unit_suffixes_and_are_unique(d17: tuple[pd.DataFrame, dict]) -> None:  # type: ignore[type-arg]
    names = list(d17[1]["features"])
    assert len(names) == len(set(names)) == 40
    units = re.compile(r"_(s|m|mps|mps2|deg|dps|bar|1pkm|pct|c|hz|db|px|idx|lux|kph|ms|n)$")
    assert all(units.search(n) for n in names), [n for n in names if not units.search(n)]
    assert {"ttc_s", "road_angle_deg"} <= set(names)


def test_missing_share(d17: tuple[pd.DataFrame, dict]) -> None:  # type: ignore[type-arg]
    # 2% of rows miss exactly one feature value, so 98% of rows stay complete for
    # multi-feature models (a per-cell rate would leave only 0.98**40 = 44% complete).
    frame, truth = d17
    per_row = frame.drop(columns="label").isna().sum(axis=1)
    assert int((per_row > 0).sum()) == 160 and int(per_row.max()) == 1
    assert truth["missing_row_share"] == 0.02 and truth["complete_row_share"] == 0.98
    hit = frame.drop(columns="label").isna().sum(axis=0)
    assert int((hit > 0).sum()) >= 30  # spread across features, not one column


def test_feature_aucs(d17: tuple[pd.DataFrame, dict]) -> None:  # type: ignore[type-arg]
    feats = d17[1]["features"]
    for f in feats.values():
        if f["kind"] in ("informative", "inverted"):  # closed form for these kinds
            assert f["auc"] == pytest.approx(
                stats.norm.cdf(abs(f["d_prime"]) / math.sqrt(2)), abs=1e-12
            )
        if f["kind"] == "noise":
            assert f["auc"] == 0.5
    assert feats["ttc_s"]["direction"] == "lower"
    assert feats["road_angle_deg"]["direction"] == "band_inside"
    assert feats["road_angle_deg"]["band"] == pytest.approx([-0.860, 0.860], abs=TOL)


def test_unit_transform_preserves_latent(d17: tuple[pd.DataFrame, dict]) -> None:  # type: ignore[type-arg]
    frame, truth = d17
    f = truth["features"]["closing_speed_mps"]
    latent = (frame["closing_speed_mps"] - f["offset"]) / f["scale"]
    pos = latent[frame.label == 1].dropna().to_numpy()
    neg = latent[frame.label == 0].dropna().to_numpy()
    assert mean_ok(pos, f["d_prime"], 1.0) and mean_ok(neg, 0.0, 1.0)


def test_tpr_at_one_percent_fpr_for_best_feature(d17: tuple[pd.DataFrame, dict]) -> None:  # type: ignore[type-arg]
    t = d17[1]
    assert t["best_feature"] == "lead_decel_mps2"
    assert t["tpr_at_fpr_0.01"] == pytest.approx(0.569, abs=TOL)


def test_bayes_linear_direction(d17: tuple[pd.DataFrame, dict]) -> None:  # type: ignore[type-arg]
    t = d17[1]
    w = t["bayes_linear_direction"]
    assert "road_angle_deg" not in w  # not Gaussian with shared covariance
    assert len(w) == 39
    # Suppressor pair: latent weights proportional to (1, -0.8) / (1 - 0.64), then per unit scale.
    cam, mp = t["features"]["lane_curv_cam_1pkm"], t["features"]["lane_curv_map_1pkm"]
    ratio = (w["lane_curv_map_1pkm"] * mp["scale"]) / (w["lane_curv_cam_1pkm"] * cam["scale"])
    assert ratio == pytest.approx(-0.8, abs=1e-9)
    noise = [k for k, f in t["features"].items() if f["kind"] == "noise"]
    assert all(w[k] == 0.0 for k in noise)
    assert 0.9 < t["bayes_linear_auc"] < 1.0


def test_d18_same_model_larger() -> None:
    d17, d18 = generate("D17"), generate("D18")
    assert d18.frame.shape == (100_000, 41)
    assert int(d18.frame.label.sum()) == 10_000
    assert d18.truth["features"] == d17.truth["features"]
    assert d18.truth["bayes_linear_direction"] == d17.truth["bayes_linear_direction"]
    assert np.isclose(d18.truth["prevalence"], 0.10)


def test_band_and_redundant_fields(d17: tuple[pd.DataFrame, dict]) -> None:  # type: ignore[type-arg]
    feats = d17[1]["features"]
    band = feats["road_angle_deg"]
    assert "auc" not in band
    assert band["single_threshold_auc"] == 0.5
    assert band["band_score_auc"] == pytest.approx(2 / math.pi * math.atan(4.0), abs=1e-9)
    assert band["j"] == pytest.approx(0.582, abs=TOL)
    radar = feats["obj_height_radar_m"]
    assert radar["threshold"] == pytest.approx(1.5 + 0.3 * 0.5, abs=1e-12)
