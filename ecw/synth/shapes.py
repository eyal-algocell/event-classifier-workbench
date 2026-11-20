"""D04 band_feature, D11 unequal_variance, D12 discrete_ties (spec §12.2)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ecw.synth import truth_math as tm
from ecw.synth.registry import register, two_class_frame

Result = tuple[pd.DataFrame, dict[str, Any]]


@register("D04", "band_feature", n=4000, prevalence=0.5, demonstrates="Band thresholds")
def d04(rng: np.random.Generator, n_pos: int, n_neg: int, /) -> Result:
    pos = {"road_angle_deg": rng.normal(0.0, 0.5, n_pos)}
    neg = {"road_angle_deg": rng.normal(0.0, 2.0, n_neg)}
    band = tm.same_mean_band(sigma_pos=0.5, sigma_neg=2.0)
    truth = {
        "direction": "band_inside",
        "band": [-band.edge, band.edge],
        "tpr": band.tpr,
        "fpr": band.fpr,
        "j": band.j,
        # Same mean, symmetric densities: a single threshold has AUC exactly 1/2.
        "single_threshold_auc": 0.5,
        # AUC of the band score -|x| (what band ranking measures).
        "band_score_auc": tm.band_score_auc(0.5, 2.0),
    }
    return two_class_frame(pos, neg), {"features": {"road_angle_deg": truth}}


@register(
    "D11",
    "unequal_variance",
    n=4000,
    prevalence=0.5,
    demonstrates="Non-concave ROC, band (outside)",
)
def d11(rng: np.random.Generator, n_pos: int, n_neg: int, /) -> Result:
    mu_p, s_p, mu_n, s_n = 1.0, 2.0, 0.0, 1.0
    pos = {"f1": rng.normal(mu_p, s_p, n_pos)}
    neg = {"f1": rng.normal(mu_n, s_n, n_neg)}
    a, b = (mu_p - mu_n) / s_p, s_n / s_p
    fpr = np.linspace(0.0, 1.0, 101)
    tpr = tm.binormal_roc(a, b, fpr)
    tpr[0], tpr[-1] = 0.0, 1.0
    out = tm.binormal_outside_band(mu_p, s_p, mu_n, s_n)
    truth = {
        "direction": "upper",
        "binormal_a": a,
        "binormal_b": b,
        "auc": tm.binormal_auc(a, b),
        "analytical_roc": np.column_stack([fpr, tpr]).tolist(),
        "best_single_j": tm.best_single_threshold_j(mu_p, s_p, mu_n, s_n),
        "best_outside_band": {
            "low": out.low,
            "high": out.high,
            "tpr": out.tpr,
            "fpr": out.fpr,
            "j": out.j,
        },
    }
    return two_class_frame(pos, neg), {"features": {"f1": truth}}


@register(
    "D12",
    "discrete_ties",
    n=3000,
    prevalence=0.5,
    demonstrates="Ties, diagonal ROC segments, threshold placement",
)
def d12(rng: np.random.Generator, n_pos: int, n_neg: int, /) -> Result:
    pos = {"count": rng.poisson(3.0, n_pos).astype(np.int64)}
    neg = {"count": rng.poisson(1.5, n_neg).astype(np.int64)}
    truth = {"direction": "upper", "auc": tm.poisson_auc(3.0, 1.5)}
    # Zero is ~14% of rows at the column's extreme; V7 must not call it a sentinel (N20).
    expected = {"has_ties": True, "warnings": []}
    return two_class_frame(pos, neg), {"features": {"count": truth}, "expected": expected}
