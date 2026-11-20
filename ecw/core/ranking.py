"""Feature ranking table (spec §5.5) and the profile's separation columns (spec §4).

Every row uses the direction-corrected AUC and states it. A feature that cannot be
analysed (no values, or no values for one class, after handling choices) gets a row
with a message instead of numbers, and sorts last with the V9-excluded features.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ecw.core.ci import delong, delong_paired
from ecw.core.criteria import ConfusionPoints, CriterionSpec, choose
from ecw.core.dataset import Dataset
from ecw.core.direction import resolve_direction
from ecw.core.metrics import ks
from ecw.core.roc import confusion_curve, partial_auc
from ecw.core.warnings import auc_ci_wide

DEFAULT_ALPHA = 0.1  # spec §5.2 default pAUC range; also the target FPR when none is set
SPARK_BINS = 20


def _unavailable(ds: Dataset, name: str) -> str | None:
    v = ds.feature(name)
    if v.values.size == 0:
        return "No values after handling choices"
    if not (v.y == 1).any():
        return "No values for true events after handling choices"
    if not (v.y == 0).any():
        return "No values for false events after handling choices"
    return None


def _sparkline(values: np.ndarray, y: np.ndarray) -> dict[str, list[float] | list[int]]:
    lo, hi = float(values.min()), float(values.max())
    if lo == hi:
        lo, hi = lo - 0.5, hi + 0.5
    edges = np.linspace(lo / 2, hi / 2, SPARK_BINS + 1) * 2  # no overflow at extreme values
    return {
        "edges": [float(e) for e in edges],
        "pos": np.histogram(values[y == 1], bins=edges)[0].tolist(),
        "neg": np.histogram(values[y == 0], bins=edges)[0].tolist(),
    }


def feature_row(
    ds: Dataset, name: str, *, target_fpr: float | None = None, pauc_alpha: float | None = None
) -> dict[str, Any]:
    j = ds.features.index(name)
    missing_pct = 100.0 * float(np.isnan(ds.X[:, j]).mean()) if len(ds.y) else 0.0
    row: dict[str, Any] = {
        "feature": name,
        "missing_pct": missing_pct,
        "auc_label": "direction-corrected",
        "target_fpr_used": target_fpr if target_fpr is not None else DEFAULT_ALPHA,
    }
    reason = _unavailable(ds, name)
    if reason is not None:
        return row | {
            "unavailable": reason,
            "direction": None,
            "auc_corrected": None,
            "pauc": None,
            "ks": None,
            "tpr_at_target_fpr": None,
            "youden_j": None,
            "youden_threshold": None,
            "sparkline": None,
        }
    v = ds.feature(name)
    d = resolve_direction(v.values, v.y)
    curve = confusion_curve(v.values, v.y, d.direction)
    pts = ConfusionPoints.from_curve(curve)
    youden = choose(pts, CriterionSpec("youden"))
    target = choose(pts, CriterionSpec("target_fpr", {"alpha": row["target_fpr_used"]}))
    # N17: pAUC is measured up to the target FPR when one is set, else up to 0.1.
    p = partial_auc(curve, pauc_alpha if pauc_alpha is not None else row["target_fpr_used"])
    ci = delong(v.values, v.y, d.direction).ci()
    wide = auc_ci_wide(ci)
    return row | {
        "unavailable": None,
        "direction": d.direction,
        "auc_corrected": d.corrected_auc,
        "auc_ci": ci,
        "warnings": [wide.key] if wide else [],
        "pauc": {"raw": p.raw, "standardized": p.standardized, "alpha": p.alpha},
        "ks": ks(curve),
        "tpr_at_target_fpr": float(curve.tpr[target.index]),
        "youden_j": youden.value,
        "youden_threshold": float(curve.thresholds[youden.index]),
        "sparkline": _sparkline(v.values, v.y),
    }


def rank_features(
    ds: Dataset,
    *,
    excluded: set[str] | None = None,
    target_fpr: float | None = None,
    pauc_alpha: float | None = None,
) -> list[dict[str, Any]]:
    """All features, sorted by direction-corrected AUC; excluded and unavailable last."""
    excluded = excluded or set()
    rows = []
    for name in ds.features:
        row = feature_row(ds, name, target_fpr=target_fpr, pauc_alpha=pauc_alpha)
        row["excluded"] = name in excluded or row["unavailable"] is not None
        rows.append(row)

    def key(r: dict[str, Any]) -> tuple[bool, float]:
        a = r["auc_corrected"]
        return (r["excluded"], -a if a is not None else float("inf"))

    return sorted(rows, key=key)


def with_separation(rows: list[dict[str, Any]], ds: Dataset) -> list[dict[str, Any]]:
    """Fill the profile table's AUC (direction-corrected) and KS columns."""
    out = []
    for r in rows:
        fr = feature_row(ds, r["feature"])
        out.append(r | {"auc": fr["auc_corrected"], "ks": fr["ks"]})
    return out


def pairwise_delong(ds: Dataset, rows: list[dict[str, Any]], top_k: int = 5) -> dict[str, Any]:
    """Paired DeLong p-values between the top-k available features (expert mode, §5.5).

    Each pair uses the rows where both features are present, each score oriented by its
    own direction so both read "higher = more likely true".
    """
    top = [r for r in rows if r.get("auc_corrected") is not None][:top_k]
    names = [r["feature"] for r in top]
    k = len(names)
    p = np.full((k, k), np.nan)
    for i in range(k):
        for j in range(i + 1, k):
            X, y, _ = ds.matrix([names[i], names[j]])
            keep = ~np.isnan(X).any(axis=1)
            if (y[keep] == 1).sum() < 2 or (y[keep] == 0).sum() < 2:
                continue
            sign = [1.0 if top[t]["direction"] == "upper" else -1.0 for t in (i, j)]
            res = delong_paired(y[keep], sign[0] * X[keep, 0], sign[1] * X[keep, 1])
            p[i, j] = p[j, i] = res.p
    return {"features": names, "p": [[None if np.isnan(v) else float(v) for v in row] for row in p]}
