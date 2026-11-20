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
