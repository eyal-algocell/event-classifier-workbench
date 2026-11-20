"""D05 rare_events, D06–D08 linear combinations, D16 small_sample (spec §12.2)."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from ecw.synth import truth_math as tm
from ecw.synth.gaussian import gaussian_feature_truth
from ecw.synth.registry import register, two_class_frame

Result = tuple[pd.DataFrame, dict[str, Any]]

# Expected value of sklearn's average precision for D05's f1 at the dataset's own size
# (n = 10,000, 100 positives), from scripts/mc_d05_ap.py: 5,000 replications, seeds
# 1,000,000 + i. At this size the estimator sits above the population AP, and S17
# compares the engine with "Monte Carlo truth", so both values are recorded.
D05_AP_MC: dict[str, Any] = {
    "n": 10000,
    "n_pos": 100,
    "value": 0.276868,
    "sd": 0.044544,
    "se": 0.000630,
    "replications": 5000,
    "first_seed": 1_000_000,
    "method": "sklearn.metrics.average_precision_score",
}


def _gaussian_columns(
    rng: np.random.Generator, n_pos: int, n_neg: int, shifts: dict[str, float]
) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    pos = {k: rng.normal(d, 1.0, n_pos) for k, d in shifts.items()}
    neg = {k: rng.normal(0.0, 1.0, n_neg) for k in shifts}
    return pos, neg


@register(
    "D05", "rare_events", n=10000, prevalence=0.01, demonstrates="PR curve, accuracy trap, wide CIs"
)
def d05(rng: np.random.Generator, n_pos: int, n_neg: int, /) -> Result:
    shifts = {"f1": 2.0, "f2": 1.0, "noise1": 0.0, "noise2": 0.0, "noise3": 0.0}
    pos, neg = _gaussian_columns(rng, n_pos, n_neg, shifts)
    prevalence = n_pos / (n_pos + n_neg)
    feats = {k: gaussian_feature_truth(d) for k, d in shifts.items()}
    feats["f1"]["average_precision_population"] = tm.average_precision_equal_variance(
        2.0, prevalence
    )
    if (n_pos, n_pos + n_neg) == (D05_AP_MC["n_pos"], D05_AP_MC["n"]):
        feats["f1"]["average_precision_mc"] = dict(D05_AP_MC)
    extra = {
        "features": feats,
        "always_false_accuracy": n_neg / (n_pos + n_neg),
        "expected": {"pr_promoted": True, "warnings": ["V11"]},
    }
    return two_class_frame(pos, neg), extra


@register(
    "D06", "weak_features_combine", n=5000, prevalence=0.5, demonstrates="Linear combination gains"
)
def d06(rng: np.random.Generator, n_pos: int, n_neg: int, /) -> Result:
    shifts = {"f1": 1.0, "f2": 1.0, "f3": 1.0}
    pos, neg = _gaussian_columns(rng, n_pos, n_neg, shifts)
    combined = {
        "best_pair_auc": tm.auc_mahalanobis(math.sqrt(2.0)),
        "auc": tm.auc_mahalanobis(math.sqrt(3.0)),
        "direction": (np.ones(3) / math.sqrt(3.0)).tolist(),
    }
    feats = {k: gaussian_feature_truth(d) for k, d in shifts.items()}
    return two_class_frame(pos, neg), {"features": feats, "combined": combined}


@register("D07", "suppressor", n=5000, prevalence=0.5, demonstrates="A useless-alone feature helps")
def d07(rng: np.random.Generator, n_pos: int, n_neg: int, /) -> Result:
    shift = np.array([1.0, 0.0])
    cov = np.array([[1.0, 0.8], [0.8, 1.0]])
    p = rng.multivariate_normal(shift, cov, n_pos, method="cholesky")
    q = rng.multivariate_normal(np.zeros(2), cov, n_neg, method="cholesky")
    delta, w = tm.mahalanobis(shift, cov)
    combined = {"auc": tm.auc_mahalanobis(delta), "direction": (w / np.linalg.norm(w)).tolist()}
    feats = {"f1": gaussian_feature_truth(1.0), "f2": gaussian_feature_truth(0.0)}
    frame = two_class_frame({"f1": p[:, 0], "f2": p[:, 1]}, {"f1": q[:, 0], "f2": q[:, 1]})
    return frame, {"features": feats, "combined": combined, "within_class_correlation": 0.8}


@register(
    "D08",
    "redundant_pair",
    n=5000,
    prevalence=0.5,
    demonstrates="Collinearity warning, 'no significant gain' verdict",
)
def d08(rng: np.random.Generator, n_pos: int, n_neg: int, /) -> Result:
    f1p, f1n = rng.normal(1.5, 1.0, n_pos), rng.normal(0.0, 1.0, n_neg)
    f2p = f1p + rng.normal(0.0, 0.2, n_pos)
    f2n = f1n + rng.normal(0.0, 0.2, n_neg)
    # f2 = f1 + independent noise: given f1, f2 carries no class information, so the
    # Bayes-optimal combination is f1 alone.
    f2_dprime = 1.5 / math.sqrt(1.0 + 0.2**2)
    feats = {
        "f1": gaussian_feature_truth(1.5),
        "f2": {"direction": "upper", "auc": tm.auc_equal_variance(f2_dprime), "d_prime": f2_dprime},
    }
    expected = {"warnings": ["V12"], "findings": [{"rule": "V12", "pair": ["f1", "f2"]}]}
    combined = {"auc": feats["f1"]["auc"], "direction": [1.0, 0.0]}
    frame = two_class_frame({"f1": f1p, "f2": f2p}, {"f1": f1n, "f2": f2n})
    return frame, {"features": feats, "combined": combined, "expected": expected}


@register(
    "D16",
    "small_sample",
    n=60,
    prevalence=0.5,
    demonstrates="Uncertainty warnings, stability panel",
)
def d16(rng: np.random.Generator, n_pos: int, n_neg: int, /, *, separation: float = 1.0) -> Result:
    pos, neg = _gaussian_columns(rng, n_pos, n_neg, {"f1": separation})
    expected = {"warnings": ["auc_ci_wide"], "stability": "unstable"}
    return two_class_frame(pos, neg), {
        "features": {"f1": gaussian_feature_truth(separation)},
        "expected": expected,
    }
