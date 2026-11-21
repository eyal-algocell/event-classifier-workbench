"""Catalog, metric explanations and the synthetic-dataset list (spec §6, §10.2)."""

from __future__ import annotations

import json
from importlib import resources
from typing import Any

import numpy as np
from fastapi import APIRouter, Request

from ecw.api.deps import part_rows, workspace
from ecw.api.errors import ApiError
from ecw.api.routes.models import resolve_target
from ecw.core.catalog import load_catalog, your_data
from ecw.core.errors import score_margin

router = APIRouter(prefix="/api")


@router.get("/catalog")
def catalog() -> dict[str, Any]:
    return load_catalog()


@router.get("/explain/{metric}")
def explain(metric: str, request: Request, target: str | None = None) -> dict[str, Any]:
    cat = load_catalog()
    if metric not in cat:
        raise ApiError(
            404,
            "unknown_metric",
            f"There is no metric {metric!r}.",
            f"Choose one of: {', '.join(cat)}.",
        )
    entry = cat[metric]
    out = {
        k: entry.get(k)
        for k in ("name", "aliases", "meaning", "formula", "when_it_matters", "pitfall")
    }
    out["key"] = metric
    out["your_data"] = None
    if target is not None:
        a = workspace(request).require()
        ds = a.dataset()
        t = resolve_target(a, ds, target)
        rows, label = part_rows(a, ds, None)
        _, pred, _ = score_margin(t.model, ds.X[rows], list(ds.features), t.feature)
        y = ds.y[rows]
        if t.feature is not None:  # the threshold screen counts rows with the value present
            keep = ~np.isnan(ds.X[rows, ds.features.index(t.feature)])
            pred, y = pred[keep], y[keep]
        tp = int((pred & (y == 1)).sum())
        fp = int((pred & (y != 1)).sum())
        fn = int((y == 1).sum()) - tp
        tn = int((y != 1).sum()) - fp
        mode = a.state.config["ui_mode"]
        line, sentence = your_data(metric, tp=tp, fp=fp, fn=fn, tn=tn, mode=mode)
        out["your_data"] = {"formula": line, "sentence": sentence}
        out["part"] = label
    return out


@router.get("/synthetic")
def synthetic_list() -> dict[str, Any]:
    from ecw.synth import registered_ids

    data = resources.files("ecw.synth") / "data"
    out = []
    for i in registered_ids():
        f = data / f"{i}.truth.json"
        truth = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
        out.append(
            {
                "id": i,
                "name": truth.get("name", i),
                "demonstrates": truth.get("demonstrates", ""),
                "n": truth.get("n"),
                "prevalence": truth.get("prevalence"),
            }
        )
    return {"datasets": out}
