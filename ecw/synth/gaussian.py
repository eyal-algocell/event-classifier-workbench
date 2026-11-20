"""D01–D03: equal-variance Gaussian features (spec §12.2)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ecw.synth import truth_math as tm
from ecw.synth.registry import register, two_class_frame


def gaussian_feature_truth(d_prime: float) -> dict[str, Any]:
    """Truth for pos N(d', 1) vs neg N(0, 1): direction, AUC, Youden threshold."""
    return {
        "d_prime": d_prime,
        "direction": "upper" if d_prime >= 0 else "lower",
        "auc": tm.auc_equal_variance(abs(d_prime)),
        "threshold": tm.youden_threshold_equal_variance(0.0, d_prime, 1.0),
    }


@register(
    "D01",
    "clean_separable",
    n=2000,
    prevalence=0.5,
    demonstrates="First ROC, a near-perfect feature",
)
def d01(
    rng: np.random.Generator, n_pos: int, n_neg: int, /, *, separation: float = 4.0
) -> tuple[pd.DataFrame, dict[str, Any]]:
    pos = {"f1": rng.normal(separation, 1.0, n_pos), "f2": rng.normal(0.0, 1.0, n_pos)}
    neg = {"f1": rng.normal(0.0, 1.0, n_neg), "f2": rng.normal(0.0, 1.0, n_neg)}
    feats = {"f1": gaussian_feature_truth(separation), "f2": gaussian_feature_truth(0.0)}
    return two_class_frame(pos, neg), {"features": feats}


D02_DPRIMES = (0.0, 0.5, 1.0, 1.5, 2.0, 3.0)


def d02_name(d_prime: float) -> str:
    return f"f_d{round(d_prime * 10):02d}"


@register(
    "D02", "gaussian_ladder", n=5000, prevalence=0.5, demonstrates="Feature ranking, AUC accuracy"
)
def d02(rng: np.random.Generator, n_pos: int, n_neg: int, /) -> tuple[pd.DataFrame, dict[str, Any]]:
    pos = {d02_name(d): rng.normal(d, 1.0, n_pos) for d in D02_DPRIMES}
    neg = {d02_name(d): rng.normal(0.0, 1.0, n_neg) for d in D02_DPRIMES}
    feats = {d02_name(d): gaussian_feature_truth(d) for d in D02_DPRIMES}
    return two_class_frame(pos, neg), {"features": feats}


@register("D03", "inverted_direction", n=3000, prevalence=0.5, demonstrates="Direction detection")
def d03(
    rng: np.random.Generator, n_pos: int, n_neg: int, /, *, separation: float = 1.5
) -> tuple[pd.DataFrame, dict[str, Any]]:
    pos = {"f1": rng.normal(-separation, 1.0, n_pos)}
    neg = {"f1": rng.normal(0.0, 1.0, n_neg)}
    return two_class_frame(pos, neg), {"features": {"f1": gaussian_feature_truth(-separation)}}
