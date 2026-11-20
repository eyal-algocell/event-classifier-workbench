"""D09 and_rule, D10 xor: labels from a rule with exactly 5% flipped (spec §12.2)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ecw.synth.registry import LABEL, register

Result = tuple[pd.DataFrame, dict[str, Any]]
FLIP_RATE = 0.05


def _flip(rng: np.random.Generator, labels: np.ndarray) -> tuple[np.ndarray, int]:
    k = round(FLIP_RATE * len(labels))
    idx = rng.choice(len(labels), size=k, replace=False)
    out = labels.copy()
    out[idx] = 1 - out[idx]
    return out, k


@register("D09", "and_rule", n=5000, prevalence=None, demonstrates="Rule search, depth-2 tree")
def d09(rng: np.random.Generator, n: int, _unused: int, /) -> Result:
    distance = rng.uniform(0.0, 60.0, n)
    angle = rng.uniform(-5.0, 10.0, n)
    rule = ((distance < 20.0) & (angle > 2.0)).astype(np.int64)
    labels, k = _flip(rng, rule)
    p_rule = (20.0 / 60.0) * (8.0 / 15.0)
    truth = {
        "rule": {"op": "AND", "terms": [["distance_m", "<", 20], ["angle_deg", ">", 2]]},
        "max_accuracy": 1.0 - FLIP_RATE,
        "prevalence_model": (1 - FLIP_RATE) * p_rule + FLIP_RATE * (1 - p_rule),
        "flipped_rows": k,
        "features": {
            "distance_m": {"direction": "lower"},
            "angle_deg": {"direction": "upper"},
        },
    }
    frame = pd.DataFrame({"distance_m": distance, "angle_deg": angle, LABEL: labels})
    return frame, truth


@register(
    "D10", "xor", n=4000, prevalence=None, demonstrates="Limits of linear models, interaction terms"
)
def d10(rng: np.random.Generator, n: int, _unused: int, /) -> Result:
    x1, x2 = rng.normal(0.0, 1.0, n), rng.normal(0.0, 1.0, n)
    labels, k = _flip(rng, (x1 * x2 > 0).astype(np.int64))
    truth = {
        "linear_auc": 0.5,
        "prevalence_model": 0.5,
        "max_accuracy": 1.0 - FLIP_RATE,
        "recovering_term": "x1*x2",
        "flipped_rows": k,
        "features": {"x1": {"auc": 0.5}, "x2": {"auc": 0.5}},
    }
    return pd.DataFrame({"x1": x1, "x2": x2, LABEL: labels}), truth
