"""Feature selection (spec §8.3): manual order, L1 path, forward stepwise; a max-features
limit (default 5) applies to all of them."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ecw.core.exceptions import EcwError
from ecw.core.models.logistic import fit_logistic
from ecw.core.models.tuning import validation_score
from ecw.core.preprocess import Preprocessor
from ecw.core.roc import auc, confusion_curve, partial_auc

MAX_FEATURES = 5
STEPWISE_MIN_GAIN = 0.005


class TooManyFeatures(EcwError, ValueError):
    code = "too_many_features"
    action = "Lower the number of features or raise the maximum."

    def __init__(self, limit: int) -> None:
        super().__init__(f"A model may use at most {limit} features; raise the limit to add more.")
        self.limit = limit


def check_limit(features: list[str], limit: int = MAX_FEATURES) -> None:
    if len(features) > limit:
        raise TooManyFeatures(limit)


def candidate_order(ranking: list[dict[str, Any]]) -> list[str]:
    """Selectable features, pre-sorted by single-feature AUC (V9 and unavailable left out)."""
    rows = [r for r in ranking if not r.get("excluded") and r.get("auc_corrected") is not None]
    return [r["feature"] for r in sorted(rows, key=lambda r: -r["auc_corrected"])]


def l1_path(
    Z_train: NDArray[np.float64],
    y_train: NDArray[np.int8],
    Z_val: NDArray[np.float64],
    y_val: NDArray[np.int8],
    names: list[str],
    *,
    n_steps: int = 30,
    target_fpr: float | None = None,
    limit: int = MAX_FEATURES,
    seed: int,
) -> list[dict[str, Any]]:
    """L1 logistic regression over log-spaced C, weakest regularization last."""
    alpha = target_fpr if target_fpr is not None else 0.1
    out = []
    for C in np.logspace(-3, 1, n_steps):
        fit = fit_logistic(Z_train, y_train, C=float(C), l1_ratio=1.0, seed=seed)
        feats = [names[i] for i in fit.nonzero]
        s = fit.decision(Z_val)
        curve = confusion_curve(s, y_val, "upper")
        out.append(
            {
                "C": float(C),
                "features": feats,
                "val_auc": auc(curve),
                "val_pauc": partial_auc(curve, alpha).standardized,
                "over_limit": len(feats) > limit,
            }
        )
    return out


@dataclass(frozen=True)
class StepwiseResult:
    selected: list[str]
    stopped: str
    trace: list[dict[str, Any]] = field(default_factory=list)


def forward_stepwise(
    X_train: NDArray[np.float64],
    y_train: NDArray[np.int8],
    X_val: NDArray[np.float64],
    y_val: NDArray[np.int8],
    names: list[str],
    *,
    target_fpr: float | None,
    seed: int,
    max_features: int = MAX_FEATURES,
    min_gain: float = STEPWISE_MIN_GAIN,
) -> StepwiseResult:
    """Add the feature that most improves the validation score; stop below a gain of 0.005
    or at the feature limit."""
    selected: list[int] = []
    current = 0.5  # chance level of both AUC and standardized pAUC
    trace: list[dict[str, Any]] = [{"step": 0, "features": [], "score": current, "gain": 0.0}]
    stopped = "max_features"
    while len(selected) < max_features:
        best_j, best_score = -1, -np.inf
        for j in range(len(names)):
            if j in selected:
                continue
            cols = [*selected, j]
            pre = Preprocessor.fit(X_train[:, cols], [names[c] for c in cols])
            fit = fit_logistic(pre.transform(X_train[:, cols]), y_train, C=1.0, seed=seed)
            score = validation_score(fit.decision(pre.transform(X_val[:, cols])), y_val, target_fpr)
            if score > best_score + 1e-12:
                best_j, best_score = j, score
        gain = best_score - current
        if best_j < 0 or gain < min_gain:
            stopped = f"gain_below_{min_gain:g}"
            break
        selected.append(best_j)
        current = best_score
        trace.append(
            {
                "step": len(selected),
                "features": [names[c] for c in selected],
                "score": best_score,
                "gain": gain,
            }
        )
    return StepwiseResult([names[c] for c in selected], stopped, trace)
