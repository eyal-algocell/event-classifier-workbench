"""Confusion-matrix metrics (spec §6.2–6.3).

Vocabulary: TP = true event classified true; FP = false event classified true (false
alarm); TN = false event classified false; FN = true event classified false (miss).
P = TP + FN, N = FP + TN.

Every function accepts scalars or NumPy arrays (one entry per threshold). A metric whose
denominator is zero is NaN; nothing here raises or warns for it.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray

from ecw.core.roc import Curve


def _div(num: Any, den: Any) -> Any:
    num = np.asarray(num, dtype=np.float64)
    den = np.asarray(den, dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(den != 0, num / np.where(den != 0, den, 1.0), np.nan)
    return float(out) if out.ndim == 0 else out


def compute(
    tp: ArrayLike, fp: ArrayLike, fn: ArrayLike, tn: ArrayLike, *, beta: float = 1.0
) -> dict[str, Any]:
    """All count-based metrics of spec §6.3 for one or many confusion matrices."""
    tp, fp, fn, tn = (np.asarray(v, dtype=np.float64) for v in (tp, fp, fn, tn))
    P, N = tp + fn, fp + tn
    tpr, tnr = _div(tp, P), _div(tn, N)
    b2 = beta * beta
    mcc_den = np.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
    return {
        "tpr": tpr,
        "fnr": _div(fn, P),
        "tnr": tnr,
        "fpr": _div(fp, N),
        "precision": _div(tp, tp + fp),
        "npv": _div(tn, tn + fn),
        "accuracy": _div(tp + tn, P + N),
        "balanced_accuracy": (tpr + tnr) / 2.0,
        # Count forms of Fβ: defined whenever anything is positive or called positive.
        "f1": _div(2.0 * tp, 2.0 * tp + fn + fp),
        "fbeta": _div((1.0 + b2) * tp, (1.0 + b2) * tp + b2 * fn + fp),
        "mcc": _div(tp * tn - fp * fn, mcc_den),
        "youden_j": _div(tp, P) - _div(fp, N),
        "prevalence": _div(P, P + N),
    }


def ks(curve: Curve) -> float:
    """Kolmogorov–Smirnov statistic: the largest gap between the class CDFs.

    For the rule x >= t, TPR(t) − FPR(t) = F₋(t⁻) − F₊(t⁻), so the maximum of
    |TPR − FPR| over the threshold grid is the two-sample KS statistic.
    """
    tpr: NDArray[np.float64] = curve.tp / curve.P
    fpr: NDArray[np.float64] = curve.fp / curve.N
    return float(np.max(np.abs(tpr - fpr)))


def adjust_for_prevalence(
    *, tp: int, fp: int, fn: int, tn: int, prevalence: float
) -> dict[str, Any]:
    """Precision and NPV in the data and at an expected deployment prevalence (spec §5.2).

    TPR and FPR do not depend on prevalence; precision and NPV are recomputed from them:
    precision = π·TPR / (π·TPR + (1−π)·FPR), NPV = (1−π)·TNR / ((1−π)·TNR + π·FNR).
    """
    if not 0.0 < prevalence < 1.0:
        raise ValueError(f"deployment prevalence must be in (0, 1), got {prevalence}")
    m = compute(tp, fp, fn, tn)
    pi, tpr, fpr = prevalence, m["tpr"], m["fpr"]
    return {
        "in_data": {"precision": m["precision"], "npv": m["npv"]},
        "deployment": {
            "precision": _div(pi * tpr, pi * tpr + (1 - pi) * fpr),
            "npv": _div((1 - pi) * (1 - fpr), (1 - pi) * (1 - fpr) + pi * (1 - tpr)),
        },
        "prevalence_data": m["prevalence"],
        "prevalence_deployment": pi,
    }


def prevalence_mismatch(data: float, deployment: float) -> bool:
    """Spec §6.4: the two prevalences differ by more than a factor of 2."""
    return max(data, deployment) > 2.0 * min(data, deployment)


PROB_EPS = 1e-15


def probability_metrics(p: NDArray[np.float64] | None, y: NDArray[np.int8]) -> dict[str, Any]:
    """Log loss and Brier score for probabilistic models; not applicable otherwise (§6.3)."""
    if p is None:
        return {
            "log_loss": None,
            "brier": None,
            "note": "not applicable: the model gives no probabilities",
        }
    q = np.clip(np.asarray(p, dtype=np.float64), PROB_EPS, 1.0 - PROB_EPS)
    t = np.asarray(y, dtype=np.float64)
    log_loss = float(-np.mean(t * np.log(q) + (1.0 - t) * np.log(1.0 - q)))
    brier = float(np.mean((np.asarray(p, dtype=np.float64) - t) ** 2))
    return {"log_loss": log_loss, "brier": brier}
