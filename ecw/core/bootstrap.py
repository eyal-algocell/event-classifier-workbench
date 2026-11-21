"""Bootstrap confidence intervals (spec §9.1).

Resamples are integer weight vectors: weight k means "this row drawn k times". Every
statistic then runs on the original, once-sorted data (``confusion_curve(...,
weights=w)``), with no copying.

- Stratified (default): within each class, rows are drawn with replacement, so every
  resample keeps the class counts.
- Grouped (when a group column is mapped): whole groups are drawn with replacement, so
  correlated events stay together (N02).

Intervals are percentile intervals. If the percentile interval does not contain the
full-data estimate (possible for biased statistics or tiny samples), it is widened to
include it and flagged (N31), which makes P14 hold by construction.

All draws come from ``rng_for(seed, "bootstrap", purpose)``; the first B draws of a
longer run equal a shorter run with the same seed (B = 200 is a prefix of B = 2,000).
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from ecw.core.exceptions import EcwError
from ecw.core.metrics import compute
from ecw.core.rng import rng_for
from ecw.core.roc import Curve, Direction, confusion_curve, partial_auc

B_INTERACTIVE = 200
B_REFINED = 2000


class Cancelled(EcwError):
    """The user cancelled a long bootstrap."""

    code = "cancelled"
    action = "Start the computation again when needed."
    status = 409


@dataclass(frozen=True)
class BootResult:
    estimate: float
    samples: NDArray[np.float64]
    ci: tuple[float, float]
    widened: bool
    n_failed: int = 0  # resamples whose statistic was undefined (NaN)
    method: str = "weights"


def resample_weights(
    y: NDArray[np.int8],
    *,
    groups: NDArray[np.int64] | None = None,
    B: int,
    seed: int,
    purpose: str = "default",
) -> Iterator[NDArray[np.int64]]:
    """Yield B weight vectors (one count per row)."""
    rng = rng_for(seed, "bootstrap", purpose)
    n = len(y)
    if groups is None:
        classes = [np.flatnonzero(y == c) for c in (0, 1)]
        for _ in range(B):
            w = np.zeros(n, dtype=np.int64)
            for idx in classes:
                if idx.size:
                    w += np.bincount(idx[rng.integers(0, idx.size, idx.size)], minlength=n)
            yield w
    else:
        uniq, member = np.unique(groups, return_inverse=True)
        for _ in range(B):
            draws = np.bincount(rng.integers(0, len(uniq), len(uniq)), minlength=len(uniq))
            yield draws[member].astype(np.int64)


def percentile_ci(
    samples: NDArray[np.float64], estimate: float, level: float = 0.95
) -> tuple[tuple[float, float], bool]:
    ok = samples[~np.isnan(samples)]
    if ok.size == 0:
        return (np.nan, np.nan), False
    tail = (1.0 - level) / 2.0 * 100.0
    lo, hi = (float(v) for v in np.percentile(ok, [tail, 100.0 - tail]))
    widened = False
    if not np.isnan(estimate) and not lo <= estimate <= hi:
        lo, hi, widened = min(lo, estimate), max(hi, estimate), True
    return (lo, hi), widened


def bootstrap(
    stat: Callable[[NDArray[np.int64]], float],
    y: NDArray[np.int8],
    *,
    B: int = B_INTERACTIVE,
    seed: int,
    groups: NDArray[np.int64] | None = None,
    purpose: str = "default",
    cancel: threading.Event | None = None,
    progress: Callable[[float], None] | None = None,
    batch: int = 50,
) -> BootResult:
    estimate = float(stat(np.ones(len(y), dtype=np.int64)))
    samples = np.empty(B, dtype=np.float64)
    for b, w in enumerate(resample_weights(y, groups=groups, B=B, seed=seed, purpose=purpose)):
        if cancel is not None and b % batch == 0 and cancel.is_set():
            raise Cancelled()
        try:
            samples[b] = stat(w)
        except ValueError:  # e.g. a grouped resample that lost a class
            samples[b] = np.nan
        if progress is not None and ((b + 1) % batch == 0 or b + 1 == B):
            progress((b + 1) / B)
    ci, widened = percentile_ci(samples, estimate)
    return BootResult(estimate, samples, ci, widened, int(np.isnan(samples).sum()))


# --- Metrics at a fixed threshold (spec §9.1: F1, MCC; also TPR, FPR, ...) -------------

FIXED_KEYS = ("tpr", "fpr", "tnr", "fnr", "precision", "npv", "accuracy", "f1", "fbeta", "mcc")


def fixed_threshold_cis(
    pred: NDArray[np.bool_],
    y: NDArray[np.int8],
    *,
    B: int = B_INTERACTIVE,
    seed: int,
    groups: NDArray[np.int64] | None = None,
    beta: float = 1.0,
    purpose: str = "fixed",
) -> dict[str, BootResult]:
    """Bootstrap CIs for count metrics of fixed predictions.

    Without groups, a stratified resample of positives makes TP ~ Bin(P, TP/P), and
    likewise FP ~ Bin(N, FP/N): drawing those two binomials is the same bootstrap at a
    fraction of the cost. With groups, whole groups are resampled.
    """
    pred = np.asarray(pred, dtype=bool)
    y = np.asarray(y)
    pos, neg = y == 1, y != 1
    tp, fp = int((pred & pos).sum()), int((pred & neg).sum())
    P, N = int(pos.sum()), int(neg.sum())
    full = compute(tp, fp, P - tp, N - fp, beta=beta)
    if groups is None:
        # Separate streams for TP and FP, so B = 200 is a prefix of B = 2,000 for both.
        rng_tp = rng_for(seed, "bootstrap", purpose, "tp")
        rng_fp = rng_for(seed, "bootstrap", purpose, "fp")
        TP = rng_tp.binomial(P, tp / P, B) if P else np.zeros(B)
        FP = rng_fp.binomial(N, fp / N, B) if N else np.zeros(B)
        m = compute(TP, FP, P - TP, N - FP, beta=beta)
        method = "binomial"
    else:
        samples: dict[str, list[float]] = {k: [] for k in FIXED_KEYS}
        for w in resample_weights(y, groups=groups, B=B, seed=seed, purpose=purpose):
            wtp, wfp = int(w[pred & pos].sum()), int(w[pred & neg].sum())
            wP, wN = int(w[pos].sum()), int(w[neg].sum())
            mm = compute(wtp, wfp, wP - wtp, wN - wfp, beta=beta)
            for k in FIXED_KEYS:
                samples[k].append(float(mm[k]))
        m = {k: np.asarray(v) for k, v in samples.items()}
        method = "grouped"
    out: dict[str, BootResult] = {}
    for k in FIXED_KEYS:
        arr = np.asarray(m[k], dtype=np.float64)
        ci, widened = percentile_ci(arr, float(full[k]))
        out[k] = BootResult(float(full[k]), arr, ci, widened, int(np.isnan(arr).sum()), method)
    return out


# --- Curve statistics: pAUC, TPR at a target FPR (spec §9.1) -----------------------------


def _curve_bootstrap(
    x: NDArray[np.float64],
    y: NDArray[np.int8],
    direction: Direction,
    stats: dict[str, Callable[[Curve], float]],
    *,
    B: int,
    seed: int,
    groups: NDArray[np.int64] | None,
    purpose: str,
    cancel: threading.Event | None = None,
    progress: Callable[[float], None] | None = None,
) -> dict[str, BootResult]:
    base = confusion_curve(x, y, direction)
    estimates = {k: float(f(base)) for k, f in stats.items()}
    samples = {k: np.empty(B) for k in stats}
    for b, w in enumerate(resample_weights(y, groups=groups, B=B, seed=seed, purpose=purpose)):
        if cancel is not None and b % 50 == 0 and cancel.is_set():
            raise Cancelled()
        try:
            c = confusion_curve(x, y, direction, weights=w)
            for k, f in stats.items():
                samples[k][b] = f(c)
        except ValueError:
            for k in stats:
                samples[k][b] = np.nan
        if progress is not None and ((b + 1) % 50 == 0 or b + 1 == B):
            progress((b + 1) / B)
    out = {}
    for k in stats:
        ci, widened = percentile_ci(samples[k], estimates[k])
        out[k] = BootResult(estimates[k], samples[k], ci, widened, int(np.isnan(samples[k]).sum()))
    return out


def tpr_at_fpr(curve: Curve, target: float) -> float:
    """Highest TPR among operating points with FPR <= target (the target-FPR criterion)."""
    ok = curve.fpr <= target + 1e-12
    return float(curve.tpr[ok].max())


def curve_cis(
    x: NDArray[np.float64],
    y: NDArray[np.int8],
    direction: Direction,
    *,
    B: int = B_INTERACTIVE,
    seed: int,
    alpha: float = 0.1,
    target_fpr: float = 0.1,
    groups: NDArray[np.int64] | None = None,
    purpose: str = "curve",
    cancel: threading.Event | None = None,
    progress: Callable[[float], None] | None = None,
) -> dict[str, BootResult]:
    """Percentile CIs for raw and standardized pAUC and TPR at the target FPR."""
    stats: dict[str, Callable[[Curve], float]] = {
        "pauc": lambda c: partial_auc(c, alpha).raw,
        "pauc_standardized": lambda c: partial_auc(c, alpha).standardized,
        "tpr_at_target_fpr": lambda c: tpr_at_fpr(c, target_fpr),
    }
    return _curve_bootstrap(
        x,
        y,
        direction,
        stats,
        B=B,
        seed=seed,
        groups=groups,
        purpose=purpose,
        cancel=cancel,
        progress=progress,
    )


# --- ROC confidence band (spec §9.1) -------------------------------------------------------

ROC_GRID = np.linspace(0.0, 1.0, 101)


def tpr_on_grid(curve: Curve, grid: NDArray[np.float64] = ROC_GRID) -> NDArray[np.float64]:
    """TPR at each grid FPR by linear interpolation; on a vertical segment, the top."""
    fpr, tpr = curve.fpr, curve.tpr
    k = np.searchsorted(fpr, grid, side="right") - 1  # last point with fpr <= f
    k = np.clip(k, 0, len(fpr) - 1)
    nxt = np.clip(k + 1, 0, len(fpr) - 1)
    span = fpr[nxt] - fpr[k]
    with np.errstate(invalid="ignore", divide="ignore"):
        frac = np.where(span > 0, (grid - fpr[k]) / np.where(span > 0, span, 1.0), 0.0)
    return np.asarray(tpr[k] + frac * (tpr[nxt] - tpr[k]), dtype=np.float64)


@dataclass(frozen=True)
class RocBand:
    grid: NDArray[np.float64]
    lower: NDArray[np.float64]
    upper: NDArray[np.float64]
    empirical: NDArray[np.float64]
    n_failed: int = 0


def roc_band(
    x: NDArray[np.float64],
    y: NDArray[np.int8],
    direction: Direction,
    *,
    B: int = B_INTERACTIVE,
    seed: int,
    groups: NDArray[np.int64] | None = None,
    purpose: str = "roc_band",
    cancel: threading.Event | None = None,
    progress: Callable[[float], None] | None = None,
) -> RocBand:
    """Pointwise 95% band by vertical averaging of bootstrap ROC curves on a 101-point grid.

    Resamples without both classes are skipped and counted; if none is usable the band
    collapses to the empirical curve.
    """
    empirical = tpr_on_grid(confusion_curve(x, y, direction))
    rows = []
    failed = 0
    for b, w in enumerate(resample_weights(y, groups=groups, B=B, seed=seed, purpose=purpose)):
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        try:
            rows.append(tpr_on_grid(confusion_curve(x, y, direction, weights=w)))
        except ValueError:
            failed += 1
        if progress is not None and ((b + 1) % 50 == 0 or b + 1 == B):
            progress((b + 1) / B)
    if rows:
        curves = np.vstack(rows)
        lower = np.minimum(np.percentile(curves, 2.5, axis=0), empirical)
        upper = np.maximum(np.percentile(curves, 97.5, axis=0), empirical)
    else:
        lower, upper = empirical.copy(), empirical.copy()
    lower, upper = np.maximum.accumulate(lower), np.maximum.accumulate(upper)
    lower[-1] = upper[-1] = 1.0
    return RocBand(ROC_GRID.copy(), lower, upper, empirical, failed)


# --- Paired differences (spec §8.6: bootstrap p-values for pAUC and TPR) -----------------


@dataclass(frozen=True)
class PairedBoot:
    delta: float
    samples: NDArray[np.float64]
    ci: tuple[float, float]
    p: float
    n_failed: int = 0


def paired_bootstrap(
    stat: Callable[[NDArray[np.float64], NDArray[np.int64]], float],
    y: NDArray[np.int8],
    s1: NDArray[np.float64],
    s2: NDArray[np.float64],
    *,
    B: int = B_INTERACTIVE,
    seed: int,
    groups: NDArray[np.int64] | None = None,
    purpose: str = "paired",
) -> PairedBoot:
    """Δ = stat(s1) − stat(s2) on the same resamples; two-sided p from the Δ* distribution."""
    ones = np.ones(len(y), dtype=np.int64)
    delta = float(stat(s1, ones) - stat(s2, ones))
    values = []
    for w in resample_weights(y, groups=groups, B=B, seed=seed, purpose=purpose):
        try:
            values.append(stat(s1, w) - stat(s2, w))
        except ValueError:  # a grouped resample without both classes
            values.append(np.nan)
    samples = np.array(values, dtype=np.float64)
    ci, _ = percentile_ci(samples, delta)
    ok = samples[~np.isnan(samples)]
    p = 2.0 * min(float((ok <= 0).mean()), float((ok >= 0).mean())) if ok.size else np.nan
    p = float(np.clip(p, 1.0 / B, 1.0))
    return PairedBoot(delta, samples, ci, p, int(np.isnan(samples).sum()))
