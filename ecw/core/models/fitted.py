"""Fit, choose the model threshold on Validation scores, freeze (spec §8.4).

All scores come from the deployable original-unit form (N32). With k-fold CV the
threshold is chosen on pooled out-of-fold scores and the final model is refit on
Train ∪ Validation (N29).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ecw.core.criteria import ConfusionPoints, CriterionSpec, choose
from ecw.core.deploy import LinearModel, to_deployable
from ecw.core.models.lda import fit_lda
from ecw.core.models.logistic import fit_logistic
from ecw.core.models.tuning import tune_logistic
from ecw.core.preprocess import Preprocessor
from ecw.core.roc import confusion_curve


@dataclass(frozen=True)
class FittedModel:
    family: str
    model: LinearModel  # frozen: threshold set once
    settings: dict[str, Any]
    criterion: dict[str, Any]
    seed: int
    split_version: int | None = None
    refit_on: str = "train"
    oof_scores: NDArray[np.float64] | None = None
    tuning: list[dict[str, Any]] = field(default_factory=list)
    warnings: tuple[str, ...] = ()


def _fit(
    family: str,
    X: NDArray[np.float64],
    y: NDArray[np.int8],
    names: list[str],
    settings: dict[str, Any],
    seed: int,
    pre_opts: dict[str, Any],
) -> LinearModel:
    pre = Preprocessor.fit(X, names, **pre_opts)
    Z = pre.transform(X)
    if family == "logistic":
        fit = fit_logistic(
            Z,
            y,
            C=settings["C"],
            l1_ratio=settings.get("l1_ratio", 0.0),
            class_weight=settings.get("class_weight"),
            seed=seed,
        )
    elif family == "lda":
        fit = fit_lda(Z, y, shrinkage=settings.get("shrinkage", "auto"))
    else:
        raise ValueError(f"unknown linear family {family!r}")
    return to_deployable(pre, fit.coef, fit.intercept)


def _threshold(scores: NDArray[np.float64], y: NDArray[np.int8], spec: CriterionSpec) -> float:
    c = confusion_curve(scores, y, "upper")
    return float(c.thresholds[choose(ConfusionPoints.from_curve(c), spec).index])


def fit_and_freeze(
    family: str,
    X_train: NDArray[np.float64],
    y_train: NDArray[np.int8],
    X_val: NDArray[np.float64] | None,
    y_val: NDArray[np.int8] | None,
    names: list[str],
    spec: CriterionSpec,
    *,
    seed: int,
    settings: dict[str, Any] | None = None,
    target_fpr: float | None = None,
    folds: list[tuple[NDArray[np.int64], NDArray[np.int64]]] | None = None,
    split_version: int | None = None,
    pre_opts: dict[str, Any] | None = None,
) -> FittedModel:
    settings = dict(settings or {})
    pre_opts = dict(pre_opts or {})
    tuning: list[dict[str, Any]] = []
    if family == "logistic" and "C" not in settings:
        pre = Preprocessor.fit(X_train, names, **pre_opts)
        if folds is None:
            assert X_val is not None and y_val is not None
            res = tune_logistic(
                pre.transform(X_train),
                y_train,
                pre.transform(X_val),
                y_val,
                target_fpr=target_fpr,
                l1_ratio=settings.get("l1_ratio", 0.0),
                seed=seed,
            )
        else:
            res = tune_logistic(
                pre.transform(X_train),
                y_train,
                None,
                None,
                folds=folds,
                target_fpr=target_fpr,
                l1_ratio=settings.get("l1_ratio", 0.0),
                seed=seed,
            )
        settings["C"] = res.best["C"]
        tuning = res.grid
    criterion = {"name": spec.name, "params": dict(spec.params)}
    if folds is None:
        assert X_val is not None and y_val is not None
        model = _fit(family, X_train, y_train, names, settings, seed, pre_opts)
        t = _threshold(model.score(X_val), y_val, spec)
        return FittedModel(
            family,
            replace(model, threshold=t),
            settings,
            criterion,
            seed,
            split_version,
            "train",
            None,
            tuning,
        )
    oof = np.full(len(y_train), np.nan)
    for fit_idx, hold_idx in folds:
        m = _fit(family, X_train[fit_idx], y_train[fit_idx], names, settings, seed, pre_opts)
        oof[hold_idx] = m.score(X_train[hold_idx])
    t = _threshold(oof, y_train, spec)
    model = _fit(family, X_train, y_train, names, settings, seed, pre_opts)
    return FittedModel(
        family,
        replace(model, threshold=t),
        settings,
        criterion,
        seed,
        split_version,
        "train+validation",
        oof,
        tuning,
    )
