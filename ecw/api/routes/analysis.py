"""Error analysis endpoints (spec §8.7, §9.3–9.4): the error table, its CSV, slices,
the two-feature view and manual boundaries."""

from __future__ import annotations

import datetime as dt
from typing import Any

import numpy as np
from fastapi import APIRouter, Query, Request
from fastapi.responses import Response
from numpy.typing import NDArray
from pydantic import BaseModel

from ecw.api.deps import TestPartLocked, feature_index, workspace
from ecw.api.errors import ApiError
from ecw.api.jsonable import jsonable
from ecw.api.routes.models import Target, resolve_target, summary
from ecw.api.workspace import Active
from ecw.core.dataset import Dataset
from ecw.core.deploy import LinearModel
from ecw.core.errors import ErrorTable, contribution_baseline, contributions, error_csv, error_table
from ecw.core.mapping import Role
from ecw.core.parts import TestLocked
from ecw.core.slices import FeatureQuantiles, slice_table
from ecw.core.testlock import TestEvaluation, TestLock
from ecw.core.twofeature import two_feature_view

router = APIRouter(prefix="/api")
PART_INDEX = {"train": 0, "validation": 1, "test": 2}


def _rows(a: Active, ds: Dataset, part: str) -> NDArray[np.bool_]:
    key = part.strip().lower()
    res = a.split_result(ds)
    if res is None:
        if key in ("all", "train"):
            return np.ones(len(ds.y), dtype=bool)
        raise ApiError(
            409,
            "no_split",
            f"There is no {key} part: no split is confirmed yet.",
            "Confirm a split on the Split screen first.",
        )
    if key not in PART_INDEX:
        raise ApiError(
            422, "unknown_part", f"Unknown part {part!r}.", "Use train, validation or test."
        )
    return res.mask(PART_INDEX[key])


def _lock(a: Active) -> TestLock:
    lock = TestLock()
    for e in a.state.log["test_evaluations"]:
        lock._entries.append(  # noqa: SLF001 - rebuilt from the session's append-only log
            TestEvaluation(
                e["n"],
                dt.datetime.fromisoformat(e["timestamp"]),
                e["config_name"],
                e["config"],
                e["split_version"],
                e["results"],
            )
        )
    return lock


def _metadata(a: Active, ds: Dataset, rows: NDArray[np.bool_]) -> dict[str, list[Any]]:
    m = a.mapping()
    if m is None or a.table is None:
        return {}
    pos = {int(r): i for i, r in enumerate(a.table.row_ids)}
    idx = [pos[int(r)] for r in ds.row_ids[rows]]
    return {
        c: [str(v) for v in a.table.frame[c].to_numpy()[idx]] for c in m.columns_with(Role.METADATA)
    }


def _table(a: Active, target: str, part: str, delta: float) -> tuple[ErrorTable, Target]:
    ds = a.dataset()
    t = resolve_target(a, ds, target)
    rows = _rows(a, ds, part)
    lock, name = None, None
    if part.strip().lower() == "test":
        lock = _lock(a)
        version = a.state.config["split"]["active_version"]
        match = next(
            (
                e
                for e in lock.entries
                if e.config == jsonable(t.config) and e.split_version == version
            ),
            None,
        )
        if match is None:
            raise TestPartLocked()
        name = match.config_name
    try:
        table = error_table(
            t.model,
            ds.X[rows],
            ds.y[rows],
            ds.row_ids[rows],
            list(ds.features),
            train_std=t.train_std if t.train_std > 0 else 1.0,
            feature=t.feature,
            delta=delta,
            metadata=_metadata(a, ds, rows) or None,
            part=part,
            lock=lock,
            config_name=name,
            config=jsonable(t.config),
            split_version=a.state.config["split"]["active_version"],
        )
    except TestLocked as e:
        raise TestPartLocked() from e
    return table, t


@router.get("/errors")
def errors(
    request: Request,
    target: str,
    part: str = "validation",
    tab: str = "all",
    delta: float = Query(0.25, ge=0.0, allow_inf_nan=False),
    offset: int = Query(0, ge=0),
    limit: int = 100,
) -> dict[str, Any]:
    a = workspace(request).require()
    table, t = _table(a, target, part, delta)
    if tab not in table.tabs:
        raise ApiError(422, "unknown_tab", f"Unknown tab {tab!r}.", "Use fp, fn, near or all.")
    rows = table.tabs[tab]
    limit = max(1, min(limit, 1000))
    page = [dict(r) for r in rows[offset : offset + limit]]
    _add_contributions(a, t, page)
    return {
        "columns": table.columns,
        "rows": jsonable(page),
        "total": len(rows),
        "offset": offset,
        "tab": tab,
        "delta": table.delta,
        "part": table.part,
        "counts": {k: len(v) for k, v in table.tabs.items()},
    }


@router.get("/errors.csv")
def errors_csv(
    request: Request, target: str, part: str = "validation", tab: str = "all", delta: float = 0.25
) -> Response:
    a = workspace(request).require()
    table, t = _table(a, target, part, delta)
    if tab not in table.tabs:
        raise ApiError(422, "unknown_tab", f"Unknown tab {tab!r}.", "Use fp, fn, near or all.")
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in t.name)
    filename = f"errors_{safe}_{table.part}_{tab}.csv"
    return Response(
        error_csv(table, tab),
        media_type="text/csv; charset=utf-8",
        headers={"content-disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/slices")
def slices(request: Request, target: str, feature: str, part: str = "validation") -> dict[str, Any]:
    a = workspace(request).require()
    ds = a.dataset()
    t = resolve_target(a, ds, target)
    feature_index(ds, feature)
    if part.strip().lower() == "test":
        raise TestPartLocked()
    rows = _rows(a, ds, part)
    X = ds.X[rows]
    if t.feature is not None:
        pred = t.model.predict(X[:, ds.features.index(t.feature)])
    else:
        cols = [ds.features.index(f) for f in t.model.features]
        pred = t.model.predict(X[:, cols])
    table = slice_table(FeatureQuantiles(feature), X, list(ds.features), ds.y[rows], pred)
    return {"slices": jsonable(table), "feature": feature, "part": part}


@router.get("/two-feature")
def two_feature(request: Request, model: str, x: str, y: str) -> dict[str, Any]:
    a = workspace(request).require()
    ds = a.dataset()
    feature_index(ds, x)
    feature_index(ds, y)
    if x == y:
        raise ApiError(
            422,
            "invalid_request",
            "Choose two different features.",
            "Pick another feature for one of the axes.",
        )
    t = resolve_target(a, ds, f"model:{model}")
    res = a.split_result(ds)
    # Train and Validation (never Test): the model is fitted on Train, judged on Validation
    rows = res.assignment != 2 if res is not None else np.ones(len(ds.y), dtype=bool)
    view = two_feature_view(t.model, ds.X[rows], ds.y[rows], x, y, list(ds.features))
    out: dict[str, Any] = jsonable(view)
    out["part"] = "Train and Validation" if res is not None else "all data"
    return out


class ManualBody(BaseModel):
    kind: str
    x: str
    y: str
    p1: list[float] | None = None
    p2: list[float] | None = None
    positive_side: list[float] | None = None
    op1: str | None = None
    t1: float | None = None
    op2: str | None = None
    t2: float | None = None
    combine: str = "AND"
    name: str | None = None
    revision: int


@router.post("/two-feature/manual")
def manual(body: ManualBody, request: Request) -> dict[str, Any]:
    ws = workspace(request)
    a = ws.require()
    ds = a.dataset()
    feature_index(ds, body.x)
    feature_index(ds, body.y)
    if body.kind == "line":
        if body.p1 is None or body.p2 is None or body.positive_side is None:
            raise ApiError(
                422,
                "invalid_request",
                "A manual line needs p1, p2 and positive_side.",
                "Drag both ends of the line and pick the event side.",
            )
        if body.p1 == body.p2:
            raise ApiError(
                422,
                "invalid_request",
                "The two points of a line must differ.",
                "Drag the line's ends apart.",
            )
        family = "manual_line"
        settings: dict[str, Any] = {
            "p1": body.p1,
            "p2": body.p2,
            "positive_side": body.positive_side,
        }
    elif body.kind == "rule":
        ops = {"<", "<=", ">", ">="}
        if body.op1 not in ops or body.op2 not in ops or body.t1 is None or body.t2 is None:
            raise ApiError(
                422,
                "invalid_request",
                "A manual rule needs two conditions.",
                "Give an operator (<, <=, >, >=) and a threshold for each axis.",
            )
        if body.combine not in ("AND", "OR"):
            raise ApiError(
                422, "invalid_request", "Combine conditions with AND or OR.", "Choose AND or OR."
            )
        family = "manual_rule"
        settings = {
            "op1": body.op1,
            "t1": body.t1,
            "op2": body.op2,
            "t2": body.t2,
            "combine": body.combine,
        }
    else:
        raise ApiError(
            422, "invalid_request", f"Unknown manual boundary {body.kind!r}.", "Use line or rule."
        )
    models = a.state.config["models"]
    n = 1 + max((int(m["id"][1:]) for m in models), default=0)
    spec = {
        "id": f"m{n}",
        "name": body.name or f"manual {body.kind}",
        "family": family,
        "features": [body.x, body.y],
        "settings": settings,
        "criterion": None,
    }
    out = summary(a, ds, spec)
    a.state.commit({"models": [*models, spec]}, revision=body.revision)
    ws.persist(a)
    out["revision"] = a.state.revision
    return out


def _add_contributions(a: Active, t: Target, page: list[dict[str, Any]]) -> None:
    """Per-term contribution bars for linear models (spec §9.3); None otherwise."""
    model = t.model
    if not isinstance(model, LinearModel):
        for r in page:
            r["contributions"] = None
            r["contributions_baseline"] = None
        return
    ds = a.dataset()
    res = a.split_result(ds)
    tr = res.mask(0) if res is not None else np.ones(len(ds.y), dtype=bool)
    names = list(ds.features)
    base = contribution_baseline(model, ds.X[tr], names)
    identity = all(model.transforms[f].kind == "identity" for f in model.features)
    for r in page:
        x = np.array([float("nan") if r.get(f) is None else float(r[f]) for f in names])
        bars = contributions(model, x, names, base)
        r["contributions"] = bars
        if identity:
            # the reference point in original units: present features at their Train mean
            ref = np.array(
                [
                    [
                        x[names.index(f)] if np.isnan(x[names.index(f)]) else base[f]
                        for f in model.features
                    ]
                ]
            )
            r["contributions_baseline"] = float(model.score(ref)[0])
        else:
            r["contributions_baseline"] = float(r["score"]) - sum(b["value"] for b in bars or [])
