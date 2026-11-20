"""Hyperparameter selection (spec §8.4).

The selection score is pAUC up to the target FPR when one is set, else AUC, computed on
Validation — or the mean over k-fold CV folds of Train ∪ Validation. Test rows are never
passed in. Ties go to the more regularized model (smaller C).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ecw.core.models.logistic import fit_logistic
from ecw.core.roc import auc, confusion_curve, partial_auc

C_GRID: tuple[float, ...] = tuple(float(c) for c in np.logspace(-3, 3, 13))


def select_validation_metric(target_fpr: float | None) -> tuple[str, float | None]:
    return ("pauc", target_fpr) if target_fpr is not None else ("auc", None)


def validation_score(
    scores: NDArray[np.float64], y: NDArray[np.int8], target_fpr: float | None
) -> float:
    c = confusion_curve(scores, y, "upper")
    return partial_auc(c, target_fpr).standardized if target_fpr is not None else auc(c)


@dataclass(frozen=True)
class TuningResult:
    best: dict[str, Any]
    grid: list[dict[str, Any]] = field(default_factory=list)
    metric: str = "auc"
    cv: bool = False


def tune_logistic(
    Z_train: NDArray[np.float64],
    y_train: NDArray[np.int8],
    Z_val: NDArray[np.float64] | None,
    y_val: NDArray[np.int8] | None,
    *,
    target_fpr: float | None = None,
    l1_ratio: float = 0.0,
    class_weight: str | None = None,
    grid: tuple[float, ...] = C_GRID,
    folds: list[tuple[NDArray[np.int64], NDArray[np.int64]]] | None = None,
    seed: int,
    on_rows: Callable[[list[int]], None] | None = None,
) -> TuningResult:
    """With ``folds``, Z_train/y_train is the Train ∪ Validation pool and the fold indices
    point into it; otherwise Z_val/y_val is the Validation part."""
    metric, _ = select_validation_metric(target_fpr)
    rows = []
    for C in grid:
        if folds is None:
            assert Z_val is not None and y_val is not None
            fit = fit_logistic(
                Z_train, y_train, C=C, l1_ratio=l1_ratio, class_weight=class_weight, seed=seed
            )
            score = validation_score(fit.decision(Z_val), y_val, target_fpr)
        else:
            parts = []
            for fit_idx, hold_idx in folds:
                if on_rows is not None:
                    on_rows([*fit_idx.tolist(), *hold_idx.tolist()])
                fit = fit_logistic(
                    Z_train[fit_idx],
                    y_train[fit_idx],
                    C=C,
                    l1_ratio=l1_ratio,
                    class_weight=class_weight,
                    seed=seed,
                )
                parts.append(
                    validation_score(fit.decision(Z_train[hold_idx]), y_train[hold_idx], target_fpr)
                )
            score = float(np.mean(parts))
        rows.append({"C": C, "score": float(score)})
    top = max(r["score"] for r in rows)
    best = min((r for r in rows if r["score"] >= top - 1e-12), key=lambda r: r["C"])
    return TuningResult(dict(best), rows, metric, folds is not None)
