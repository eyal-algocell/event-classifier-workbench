"""M4-T12: single-feature statistical validation S4–S7, S13, S14, S17 (spec §14.4).

Tolerances marked * in the spec were calibrated by scripts/calibrate_tolerances.py and
frozen in the dataset truth files; tests read them from there and use different seeds.
A frozen tolerance is the calibration's 99th percentile of the error, so these tests
require at least 97% of replications within it (99% expected; 97% is 4.5 binomial SD
below) — see DECISIONS.md.
"""

from __future__ import annotations

import math

import numpy as np
import pytest
from scipy import stats

from ecw.core.band import band_front
from ecw.core.ci import delong
from ecw.core.criteria import ConfusionPoints, CriterionSpec, choose
from ecw.core.direction import resolve_direction
from ecw.core.roc import average_precision, confusion_curve
from ecw.core.validate import pr_promoted
from ecw.core.warnings import accuracy_trap
from ecw.synth import generate
from ecw.synth.truth import read_truth
from tests.helpers.datasets import DATA

pytestmark = pytest.mark.statistical
REPS = 500
SEED = 950_000
MIN_SHARE_WITHIN_FROZEN = 0.97


def tol(dataset_id: str, key: str) -> float:
    return float(read_truth(DATA / f"{dataset_id}.truth.json")["tolerances"][key]["value"])


def y_of(ds) -> np.ndarray:  # type: ignore[no-untyped-def]
    return ds.frame["label"].to_numpy(dtype=np.int8)


def test_s4_youden_threshold() -> None:
    t = tol("D02", "S4")
    within = 0
    for r in range(REPS):
        ds = generate("D02", seed=SEED + r)
        c = confusion_curve(ds.frame["f_d20"].to_numpy(), y_of(ds), "upper")
        k = choose(ConfusionPoints.from_curve(c), CriterionSpec("youden")).index
        within += abs(c.thresholds[k] - 1.0) <= t
    assert within / REPS >= MIN_SHARE_WITHIN_FROZEN, within / REPS


def test_s5_target_fpr_generalizes() -> None:
    feature = "lead_decel_mps2"
    ok = 0
    reps = 200  # each replication draws 100,000 fresh rows
    for r in range(reps):
        train = generate("D17", seed=SEED + r)
        fresh = generate("D17", n=100_000, seed=SEED + 10_000 + r)
        x, y = train.frame[feature].to_numpy(), y_of(train)
        keep = ~np.isnan(x)
        c = confusion_curve(x[keep], y[keep], "upper")
        k = choose(
            ConfusionPoints.from_curve(c), CriterionSpec("target_fpr", {"alpha": 0.01})
        ).index
        n_neg = int((y[keep] == 0).sum())
        fx, fy = fresh.frame[feature].to_numpy(), y_of(fresh)
        fkeep = ~np.isnan(fx)
        realized = float(
            ((fx[fkeep] >= c.thresholds[k]) & (fy[fkeep] == 0)).sum() / (fy[fkeep] == 0).sum()
        )
        ok += realized <= 0.01 + 3 * math.sqrt(0.01 * 0.99 / n_neg)
    assert ok / reps >= 0.95, ok / reps


def test_s6_direction() -> None:
    for r in range(REPS):
        ds = generate("D03", seed=SEED + r)
        assert resolve_direction(ds.frame["f1"].to_numpy(), y_of(ds)).direction == "lower"


def test_s7_band() -> None:
    t_edge, t_j = tol("D04", "S7_edges"), tol("D04", "S7_j")
    truth = generate("D04").truth["features"]["road_angle_deg"]
    edge, j_true = truth["band"][1], truth["j"]
    edges_ok = j_ok = 0
    for r in range(REPS):
        ds = generate("D04", seed=SEED + r)
        front = band_front(ds.frame["road_angle_deg"].to_numpy(), y_of(ds), "inside")
        ch = choose(ConfusionPoints.from_band(front), CriterionSpec("youden"))
        a, b = front.a[ch.index], front.b[ch.index]
        edges_ok += max(abs(a + edge), abs(b - edge)) <= t_edge
        j_ok += abs(ch.value - j_true) <= t_j
    assert edges_ok / REPS >= MIN_SHARE_WITHIN_FROZEN, edges_ok / REPS
    assert j_ok / REPS >= MIN_SHARE_WITHIN_FROZEN, j_ok / REPS


def test_s13_binormal_band() -> None:
    # Campbell (1994): the empirical ROC lies in the simultaneous band when both empirical
    # CDFs lie within their Kolmogorov bands, each at level sqrt(0.95) (N56).
    level = math.sqrt(0.95)
    inside = 0
    for r in range(REPS):
        ds = generate("D11", seed=SEED + r)
        x, y = ds.frame["f1"].to_numpy(), y_of(ds)
        c = confusion_curve(x, y, "upper")
        t = c.thresholds[1:-1]
        d_neg = stats.kstwo.ppf(level, c.N)
        d_pos = stats.kstwo.ppf(level, c.P)
        fpr_true = stats.norm.sf(t, 0.0, 1.0)
        tpr_true = stats.norm.sf(t, 1.0, 2.0)
        ok = (
            np.max(np.abs(c.fpr[1:-1] - fpr_true)) <= d_neg
            and np.max(np.abs(c.tpr[1:-1] - tpr_true)) <= d_pos
        )
        inside += ok
    assert inside / REPS >= 0.93, inside / REPS


def test_s14_ties() -> None:
    truth = generate("D12").truth["features"]["count"]["auc"]
    within = 0
    for r in range(REPS):
        ds = generate("D12", seed=SEED + r)
        x, y = ds.frame["count"].to_numpy(dtype=float), y_of(ds)
        res = delong(x, y)
        within += abs(res.auc - truth) <= 3 * res.se
        c = confusion_curve(x, y, "upper")
        diagonal = (np.diff(c.tp) > 0) & (np.diff(c.fp) > 0)
        assert diagonal.any()
    assert within / REPS >= 0.99, within / REPS


def test_s17_imbalance() -> None:
    mc = generate("D05").truth["features"]["f1"]["average_precision_mc"]
    within = 0
    for r in range(REPS):
        ds = generate("D05", seed=SEED + r)
        y = y_of(ds)
        prevalence = float(y.mean())
        assert pr_promoted(prevalence) and accuracy_trap(prevalence) is not None
        ap = average_precision(confusion_curve(ds.frame["f1"].to_numpy(), y, "upper"))
        within += abs(ap - mc["value"]) <= 3 * mc["sd"]
    assert within / REPS >= 0.99, within / REPS
