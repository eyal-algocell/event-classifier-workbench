"""Single-feature endpoints (spec §5): ROC/PR per feature and the feature ranking."""

from __future__ import annotations

import base64
from typing import Any, Literal

import numpy as np
from fastapi import APIRouter, Request
from numpy.typing import NDArray
from pydantic import BaseModel

from ecw.api.deps import active, feature_index, part_rows
from ecw.api.jsonable import jsonable
from ecw.core.ci import delong
from ecw.core.direction import resolve_direction
from ecw.core.ranking import pairwise_delong, rank_features
from ecw.core.roc import auc, average_precision, confusion_curve, partial_auc, pr_curve
from ecw.core.validate import excluded_from_ranking

router = APIRouter(prefix="/api")
PACK_ABOVE = 5000


def pack(a: NDArray[Any]) -> Any:
    """Plain list up to 5,000 values; above that a base64 little-endian array."""
    if a.size <= PACK_ABOVE:
        return jsonable(a)
    if np.issubdtype(a.dtype, np.integer):
        arr, dtype = a.astype("<i8"), "int64"
    else:
        arr, dtype = a.astype("<f8"), "float64"
    return {"dtype": dtype, "b64": base64.b64encode(arr.tobytes()).decode("ascii")}


class RocBody(BaseModel):
    feature: str
    part: str | None = None
    direction_mode: Literal["auto", "upper", "lower"] = "auto"
    form: Literal["threshold"] = "threshold"
    pauc_alpha: float | None = None


@router.post("/roc")
def roc(body: RocBody, request: Request) -> dict[str, Any]:
    a = active(request)
    ds = a.dataset()
    j = feature_index(ds, body.feature)
    rows, label = part_rows(a, ds, body.part)
    alpha = body.pauc_alpha or a.state.config["target_fpr"] or 0.1
    key = {
        **a.data_key(),
        "feature": body.feature,
        "part": label,
        "direction": body.direction_mode,
        "alpha": alpha,
    }

    def build() -> dict[str, Any]:
        x, y = ds.X[rows, j], ds.y[rows]
        keep = ~np.isnan(x)
        x, y = x[keep], y[keep]
        d = resolve_direction(x, y, body.direction_mode)
        c = confusion_curve(x, y, d.direction)
        pr = pr_curve(c)
        p = partial_auc(c, alpha)
        return {
            "feature": body.feature,
            "part": label,
            "n": int(len(y)),
            "direction": d.direction,
            "auto": d.auto,
            "badge": d.badge,
            "auc": auc(c),
            "auc_label": d.corrected_auc_label,
            "auc_ci": jsonable(delong(x, y, d.direction).ci()),
            "pauc": {"raw": p.raw, "standardized": p.standardized, "alpha": p.alpha},
            "ap": average_precision(c),
            "roc": {"fpr": pack(c.fp / c.N), "tpr": pack(c.tp / c.P)},
            "pr": {"recall": pack(pr.recall), "precision": pack(pr.precision)},
            "grid": {
                "thresholds": pack(c.thresholds),
                "tp": pack(c.tp),
                "fp": pack(c.fp),
                "P": c.P,
                "N": c.N,
            },
        }

    out: dict[str, Any] = a.state.cached("roc", key, build)
    return out


@router.get("/ranking")
def ranking(request: Request, pairwise: int | None = None) -> dict[str, Any]:
    a = active(request)
    ds = a.dataset()
    excluded = excluded_from_ranking(a.report())
    target = a.state.config["target_fpr"]
    rows = a.state.cached(
        "ranking",
        {**a.data_key(), "target_fpr": target},
        lambda: rank_features(ds, excluded=excluded, target_fpr=target),
    )
    out: dict[str, Any] = {"rows": jsonable(rows), "part": "all data"}
    if pairwise:
        k = max(2, min(int(pairwise), 10))
        out["pairwise"] = a.state.cached(
            "pairwise",
            {**a.data_key(), "k": k},
            lambda: jsonable(pairwise_delong(ds, rows, k)),
        )
    return out
