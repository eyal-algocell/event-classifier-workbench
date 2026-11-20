"""M1-T13: Monte Carlo cross-check of the truth files (REQ-12.1-03).

Each analytical value in a truth file is compared with an estimate from a very large
sample, computed with scikit-learn and NumPy only (never ECW code). Tolerance: 4
standard errors of the estimate.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import average_precision_score, roc_auc_score

from ecw.synth import generate

pytestmark = [pytest.mark.slow, pytest.mark.statistical]

BIG = 2_000_000
SEED = 4242


def hanley_mcneil_se(auc: float, n_pos: int, n_neg: int) -> float:
    q1, q2 = auc / (2 - auc), 2 * auc * auc / (1 + auc)
    var = (auc * (1 - auc) + (n_pos - 1) * (q1 - auc**2) + (n_neg - 1) * (q2 - auc**2)) / (
        n_pos * n_neg
    )
    return math.sqrt(var)


def empirical_auc(frame: pd.DataFrame, col: str, direction: str) -> tuple[float, float]:
    part = frame[[col, "label"]].dropna()
    y = part["label"].to_numpy()
    x = part[col].to_numpy(dtype=float)
    a = float(roc_auc_score(y, -x if direction == "lower" else x))
    return a, hanley_mcneil_se(a, int(y.sum()), int(len(y) - y.sum()))


SINGLE_FEATURE_SETS = ["D01", "D02", "D03", "D04", "D05", "D06", "D07", "D08", "D11", "D12", "D16"]


@pytest.mark.parametrize("dataset_id", SINGLE_FEATURE_SETS)
def test_feature_aucs(dataset_id: str) -> None:
    ds = generate(dataset_id, n=BIG, seed=SEED)
    for col, info in ds.truth["features"].items():
        if "auc" not in info:
            continue
        est, se = empirical_auc(ds.frame, col, info.get("direction", "upper"))
        assert abs(est - info["auc"]) <= 4 * se, (col, est, info["auc"], se)


def test_d17_feature_aucs() -> None:
    ds = generate("D17", n=500_000, seed=SEED)
    for col, info in ds.truth["features"].items():
        if "auc" not in info:
            continue
        est, se = empirical_auc(ds.frame, col, info["direction"])
        assert abs(est - info["auc"]) <= 4 * se, (col, est, info["auc"], se)


def test_d04_band_rates() -> None:
    ds = generate("D04", n=BIG, seed=SEED)
    t = ds.truth["features"]["road_angle_deg"]
    lo, hi = t["band"]
    x, y = ds.frame["road_angle_deg"].to_numpy(), ds.frame["label"].to_numpy()
    inside = (x >= lo) & (x <= hi)
    for rate, mask, key in (
        (inside[y == 1].mean(), y == 1, "tpr"),
        (inside[y == 0].mean(), y == 0, "fpr"),
    ):
        p = t[key]
        assert abs(rate - p) <= 4 * math.sqrt(p * (1 - p) / mask.sum()), key


@pytest.mark.parametrize(("dataset_id", "n"), [("D04", BIG), ("D17", 500_000)])
def test_band_score_auc(dataset_id: str, n: int) -> None:
    ds = generate(dataset_id, n=n, seed=SEED)
    info = ds.truth["features"]["road_angle_deg"]
    part = ds.frame[["road_angle_deg", "label"]].dropna()
    centre = (info["band"][0] + info["band"][1]) / 2
    y = part["label"].to_numpy()
    est = float(roc_auc_score(y, -np.abs(part["road_angle_deg"].to_numpy() - centre)))
    se = hanley_mcneil_se(est, int(y.sum()), int(len(y) - y.sum()))
    assert abs(est - info["band_score_auc"]) <= 4 * se


def test_d05_average_precision() -> None:
    truth = generate("D05").truth["features"]["f1"]["average_precision_population"]
    draws = []
    for i in range(20):
        ds = generate("D05", n=200_000, seed=SEED + i)  # large n: population value
        draws.append(average_precision_score(ds.frame["label"], ds.frame["f1"]))
    se = float(np.std(draws, ddof=1) / math.sqrt(len(draws)))
    assert abs(float(np.mean(draws)) - truth) <= 4 * se


def test_d05_average_precision_at_dataset_size() -> None:
    """Fresh replications agree with the stored Monte Carlo expectation at n = 10,000."""
    mc = generate("D05").truth["features"]["f1"]["average_precision_mc"]
    draws = [
        average_precision_score(ds.frame["label"], ds.frame["f1"])
        for ds in (generate("D05", seed=SEED + 10_000 + i) for i in range(400))
    ]
    se = math.sqrt(float(np.var(draws, ddof=1)) / len(draws) + mc["se"] ** 2)
    assert abs(float(np.mean(draws)) - mc["value"]) <= 4 * se


@pytest.mark.parametrize("dataset_id", ["D06", "D07", "D08"])
def test_combined_direction_auc(dataset_id: str) -> None:
    ds = generate(dataset_id, n=BIG, seed=SEED)
    cols = list(ds.truth["features"])
    score = ds.frame[cols].to_numpy() @ np.asarray(ds.truth["combined"]["direction"])
    y = ds.frame["label"].to_numpy()
    est = float(roc_auc_score(y, score))
    se = hanley_mcneil_se(est, int(y.sum()), int(len(y) - y.sum()))
    assert abs(est - ds.truth["combined"]["auc"]) <= 4 * se


def test_d17_bayes_linear_auc() -> None:
    ds = generate("D17", n=500_000, seed=SEED)
    w = ds.truth["bayes_linear_direction"]
    part = ds.frame[[*w, "label"]].dropna()
    score = part[list(w)].to_numpy() @ np.array(list(w.values()))
    y = part["label"].to_numpy()
    est = float(roc_auc_score(y, score))
    se = hanley_mcneil_se(est, int(y.sum()), int(len(y) - y.sum()))
    assert abs(est - ds.truth["bayes_linear_auc"]) <= 4 * se


def test_d09_prevalence_model() -> None:
    ds = generate("D09", n=BIG, seed=SEED)
    p = ds.truth["prevalence_model"]
    k = int(ds.frame["label"].sum())
    assert abs(k / BIG - p) <= 4 * math.sqrt(p * (1 - p) / BIG)


@pytest.mark.parametrize("dataset_id", ["D09", "D10"])
def test_rule_accuracy(dataset_id: str) -> None:
    ds = generate(dataset_id, n=BIG, seed=SEED)
    f = ds.frame
    rule = (f.distance_m < 20) & (f.angle_deg > 2) if dataset_id == "D09" else f.x1 * f.x2 > 0
    acc = float((rule.astype(int) == f["label"]).mean())
    assert acc == pytest.approx(ds.truth["max_accuracy"], abs=1e-12)


def test_d11_outside_band_beats_single_threshold_empirically() -> None:
    ds = generate("D11", n=BIG, seed=SEED)
    out = ds.truth["features"]["f1"]["best_outside_band"]
    x, y = ds.frame["f1"].to_numpy(), ds.frame["label"].to_numpy()
    flagged = (x < out["low"]) | (x > out["high"])
    j = flagged[y == 1].mean() - flagged[y == 0].mean()
    assert abs(j - out["j"]) <= 4 * math.sqrt(0.25 / (y == 1).sum() + 0.25 / (y == 0).sum())
