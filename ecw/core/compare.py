"""Comparison with the best single feature (spec §8.6).

Always on Validation (and on Test only after an explicit, logged evaluation). For each
fitted model: AUC [95% CI], pAUC, TPR at the target FPR, the difference from the
baseline, and paired p-values (DeLong for AUC; bootstrap for pAUC and TPR). Rule models
have no continuous score, so they report TPR/FPR at their operating point.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ecw.core.bootstrap import B_INTERACTIVE, paired_bootstrap, tpr_at_fpr
from ecw.core.ci import delong, delong_paired
from ecw.core.roc import confusion_curve, partial_auc


@dataclass(frozen=True)
class Entry:
    name: str
    role: str  # "baseline" or "model"
    scores: NDArray[np.float64] | None = None  # oriented: higher = more likely true
    predictions: NDArray[np.bool_] | None = None  # for rule models
    n_features: int = 1
    test: dict[str, Any] | None = None  # results of a logged test evaluation


@dataclass(frozen=True)
class ComparisonTable:
    rows: list[dict[str, Any]]
    roc: dict[str, tuple[NDArray[np.float64], NDArray[np.float64]]] = field(default_factory=dict)
    verdict: str | None = None


def choose_baseline(ranking: list[dict[str, Any]], override: str | None = None) -> str:
    """Highest Train direction-corrected AUC among usable features (N36), unless overridden."""
    if override is not None:
        return override
    usable = [r for r in ranking if not r.get("excluded") and r.get("auc_corrected") is not None]
    return str(max(usable, key=lambda r: r["auc_corrected"])["feature"])


def _per100(v: float) -> int:
    return int(round(v * 100))


def _signed(n: int) -> str:
    return f"−{abs(n)}" if n < 0 else str(n)


def verdict(delta_tpr: float, ci: tuple[float, float], n_features: int) -> str:
    """Plain-language verdict line, from ΔTPR at the same false-alarm rate (spec §8.6)."""
    lo, hi = _per100(ci[0]), _per100(ci[1])
    if ci[0] <= 0.0 <= ci[1]:
        return (
            f"The {n_features}-feature model shows no significant gain over the best single "
            f"feature (95% CI: {_signed(lo)} to {_signed(hi)} true events per 100)."
        )
    k = _per100(delta_tpr)
    if k == 0:  # significant but under half an event per 100
        verb = "catches" if delta_tpr > 0 else "misses"
        return (
            f"The {n_features}-feature model {verb} fewer than 1 more true event per 100 "
            f"at the same false-alarm rate (95% CI: {_signed(lo)} to {_signed(hi)})."
        )
    word = "more" if k >= 0 else "fewer"
    events = "true event" if abs(k) == 1 else "true events"
    return (
        f"The {n_features}-feature model catches {abs(k)} {word} {events} per 100 at the same "
        f"false-alarm rate (95% CI: {_signed(lo)} to {_signed(hi)})."
    )


def compare(
    entries: list[Entry],
    y: NDArray[np.int8],
    *,
    target_fpr: float = 0.1,
    B: int = B_INTERACTIVE,
    seed: int,
) -> ComparisonTable:
    y = np.asarray(y)
    base = next(e for e in entries if e.role == "baseline")
    assert base.scores is not None

    def tpr_stat(s: NDArray[np.float64], w: NDArray[np.int64]) -> float:
        return tpr_at_fpr(confusion_curve(s, y, "upper", weights=w), target_fpr)

    def pauc_stat(s: NDArray[np.float64], w: NDArray[np.int64]) -> float:
        return partial_auc(confusion_curve(s, y, "upper", weights=w), target_fpr).standardized

    rows, roc = [], {}
    best: tuple[float, tuple[float, float], int] | None = None
    for e in entries:
        row: dict[str, Any] = {"name": e.name, "role": e.role, "n_features": e.n_features}
        if e.scores is not None:
            curve = confusion_curve(e.scores, y, "upper")
            d = delong(e.scores, y)
            row |= {
                "auc": d.auc,
                "auc_ci": d.ci(),
                "pauc": partial_auc(curve, target_fpr).standardized,
                "tpr_at_target_fpr": tpr_at_fpr(curve, target_fpr),
            }
            roc[e.name] = (curve.fpr, curve.tpr)
            if e.role == "baseline":
                row |= {"delta": None, "p_auc": None, "p_pauc": None, "p_tpr": None}
            else:
                pd = delong_paired(y, e.scores, base.scores)
                tb = paired_bootstrap(
                    tpr_stat, y, e.scores, base.scores, B=B, seed=seed, purpose="compare_tpr"
                )
                pb = paired_bootstrap(
                    pauc_stat, y, e.scores, base.scores, B=B, seed=seed, purpose="compare_pauc"
                )
                row |= {
                    "delta": pd.delta,
                    "p_auc": pd.p,
                    "delta_pauc": pb.delta,
                    "p_pauc": pb.p,
                    "delta_tpr": tb.delta,
                    "delta_tpr_ci": tb.ci,
                    "p_tpr": tb.p,
                }
                if best is None or tb.delta > best[0]:
                    best = (tb.delta, tb.ci, e.n_features)
        else:
            assert e.predictions is not None
            p = np.asarray(e.predictions, dtype=bool)
            row |= {
                "auc": None,
                "auc_ci": None,
                "pauc": None,
                "p_auc": None,
                "p_pauc": None,
                "tpr": float(p[y == 1].mean()),
                "fpr": float(p[y == 0].mean()),
                "tpr_at_target_fpr": None,
                "delta": None,
                "p_tpr": None,
            }
        if e.test is not None:
            row["test"] = dict(e.test)
        rows.append(row)
    text = verdict(best[0], best[1], best[2]) if best is not None else None
    return ComparisonTable(rows, roc, text)
