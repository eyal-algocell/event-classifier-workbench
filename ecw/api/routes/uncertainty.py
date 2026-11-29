"""Uncertainty and long-running searches (spec §9.1–9.2, §15): B = 200 inline, B = 2,000
and the all-pairs rule search as cancellable background tasks."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

import numpy as np
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ecw.api.deps import feature_index, part_rows, workspace
from ecw.api.errors import ApiError
from ecw.api.jsonable import jsonable
from ecw.api.routes.single import (
    band_rule,
    committed_band,
    committed_threshold_body,
    threshold_result,
)
from ecw.api.tasks import TaskManager
from ecw.api.workspace import Active
from ecw.core.bootstrap import (
    B_INTERACTIVE,
    BootResult,
    Cancelled,
    curve_cis,
    fixed_threshold_cis,
    roc_band,
)
from ecw.core.criteria import CRITERIA, CriterionSpec
from ecw.core.rules import ThresholdRule
from ecw.core.rulesearch import search_pairs
from ecw.core.stability import threshold_stability

router = APIRouter(prefix="/api")
B_REFINED = 2000


def tasks(request: Request) -> TaskManager:
    tm: TaskManager = request.app.state.tasks
    return tm


def _boot(r: BootResult) -> dict[str, Any]:
    out: dict[str, Any] = jsonable(
        {"estimate": r.estimate, "ci": r.ci, "widened": r.widened, "n_failed": r.n_failed}
    )
    return out


class UncertaintyBody(BaseModel):
    target: dict[str, str]
    refine: bool = False


def _uncertainty_job(
    a: Active, body: UncertaintyBody, B: int
) -> Callable[[threading.Event | None, Callable[[float], None] | None], dict[str, Any]]:
    ds = a.dataset()
    f = body.target.get("feature")
    if f is None:
        raise ApiError(
            422,
            "invalid_target",
            "Uncertainty needs a feature target.",
            "Send target {feature: name}.",
        )
    j = feature_index(ds, f)
    rows, label = part_rows(a, ds, None)
    tb = committed_threshold_body(a, f)
    chosen = threshold_result(a, tb)
    direction = chosen["direction"]
    spec = (
        CriterionSpec("youden")
        if tb.criterion == "manual"
        else CriterionSpec(tb.criterion, dict(tb.params))
    )
    x, y = ds.X[rows, j], ds.y[rows]
    keep = ~np.isnan(x)
    x, y = x[keep], y[keep]
    seed = a.state.config["seed"]
    target_fpr = a.state.config["target_fpr"] or 0.1
    groups_all = a.groups(ds)
    groups = None if groups_all is None else groups_all[rows][keep]
    # the fixed intervals are at the operating point: the committed band, else the threshold
    band = committed_band(a, f)
    point = (
        band_rule(a, f, band["mode"], float(band["a"]), float(band["b"]))
        if band is not None
        else ThresholdRule(direction, float(chosen["threshold"]))
    )
    pred = point.predict(x)
    # a band was placed by hand: its stability is that of the Youden band (as for a manual
    # threshold); its edge with the wider range is the one plotted
    form = band["mode"] if band is not None else direction
    st_spec = CriterionSpec("youden") if band is not None else spec

    op_point = (
        f"band:{band['mode']}:{float(band['a'])!r}:{float(band['b'])!r}"
        if band is not None
        else chosen["point"]
    )

    def run(
        cancel: threading.Event | None, progress: Callable[[float], None] | None
    ) -> dict[str, Any]:
        def stage(k: int) -> Callable[[float], None] | None:
            if progress is None:
                return None
            return lambda p: progress((k + p) / 4)

        fixed = fixed_threshold_cis(pred, y, B=B, seed=seed, groups=groups)
        if progress is not None:
            progress(0.25)
        cc = curve_cis(
            x,
            y,
            direction,
            B=B,
            seed=seed,
            target_fpr=target_fpr,
            groups=groups,
            cancel=cancel,
            progress=stage(1),
        )
        rband = roc_band(
            x, y, direction, B=B, seed=seed, groups=groups, cancel=cancel, progress=stage(2)
        )
        st = threshold_stability(
            x, y, form, st_spec, B=B, seed=seed, groups=groups, cancel=cancel, progress=stage(3)
        )
        return {
            "feature": f,
            "part": label,
            "B": B,
            # the intervals in "fixed" hold at this threshold only (spec §10.4: no stale view)
            "threshold": None if band is not None else jsonable(chosen["threshold"]),
            "band": None
            if band is None
            else {"mode": band["mode"], "a": float(band["a"]), "b": float(band["b"])},
            "point": op_point,
            "fixed": {k: _boot(v) for k, v in fixed.items()},
            "curve": {k: _boot(v) for k, v in cc.items()},
            "roc_band": jsonable(
                {
                    "grid": rband.grid,
                    "lower": rband.lower,
                    "upper": rband.upper,
                    "empirical": rband.empirical,
                    "n_failed": rband.n_failed,
                }
            ),
            "stability": jsonable(
                {
                    "histogram": st.histogram,
                    "threshold_range": st.threshold_range,
                    "tpr_range": st.tpr_range,
                    "fpr_range": st.fpr_range,
                    "verdict": st.verdict,
                    "text": st.text,
                    "n_failed": st.n_failed,
                }
            ),
        }

    return run


def _key(a: Active, target: dict[str, str]) -> dict[str, Any]:
    return {
        **a.analysis_key(),
        "target": target,
        "features": a.state.config["features"],
        "split": a.state.config["split"],
        "seed": a.state.config["seed"],
        "target_fpr": a.state.config["target_fpr"],
    }


def refined_uncertainty(a: Active, feature: str) -> dict[str, Any]:
    """B = 2,000 intervals for ``feature`` (the report's), from the same cache that the
    Refine task fills, so neither computes them twice."""
    body = UncertaintyBody(target={"feature": feature}, refine=True)
    job = _uncertainty_job(a, body, B_REFINED)
    out: dict[str, Any] = a.state.cached(
        "uncertainty_refined", _key(a, body.target), lambda: job(None, None)
    )
    return out


def refined_if_done(a: Active, feature: str) -> dict[str, Any] | None:
    """The B = 2,000 result, if Refine has finished for this state; never starts one."""
    out: dict[str, Any] | None = a.state.peek("uncertainty_refined", _key(a, {"feature": feature}))
    return out


class Supersede:
    """The newest interactive request per (session, feature) wins: registering a key sets
    the cancel event of the request it replaces (REQ-15-01: at 100,000 rows a B = 200
    computation takes seconds, and a slider commits several times a second)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._live: dict[tuple[str, str], threading.Event] = {}

    def register(self, key: tuple[str, str]) -> threading.Event:
        ev = threading.Event()
        with self._lock:
            old = self._live.get(key)
            if old is not None:
                old.set()
            self._live[key] = ev
        return ev

    def release(self, key: tuple[str, str], ev: threading.Event) -> None:
        with self._lock:
            if self._live.get(key) is ev:
                del self._live[key]


def interactive_uncertainty(
    a: Active, feature: str, cancel: threading.Event | None = None
) -> dict[str, Any]:
    """B = 200 intervals for ``feature``, from the cache the screen's request fills."""
    body = UncertaintyBody(target={"feature": feature})
    job = _uncertainty_job(a, body, B_INTERACTIVE)
    out: dict[str, Any] = a.state.cached(
        "uncertainty", _key(a, body.target), lambda: job(cancel, None)
    )
    return out


@router.post("/uncertainty", response_model=None)
def uncertainty(body: UncertaintyBody, request: Request) -> Any:
    a = workspace(request).require()
    if not body.refine:
        if "feature" not in body.target:
            _uncertainty_job(a, body, B_INTERACTIVE)  # raises the invalid_target error
        live: Supersede = request.app.state.uncertainty_live
        live_key = (a.id, body.target["feature"])
        ev = live.register(live_key)
        try:
            return interactive_uncertainty(a, body.target["feature"], ev)
        except Cancelled as e:
            raise ApiError(
                409,
                "superseded",
                "A newer request for these intervals replaced this one.",
                "Nothing to do: the screen shows the newer result.",
            ) from e
        finally:
            live.release(live_key, ev)
    refine = _uncertainty_job(a, body, B_REFINED)
    key = _key(a, body.target)

    def job_cached(
        cancel: threading.Event | None, progress: Callable[[float], None] | None
    ) -> dict[str, Any]:
        result: dict[str, Any] = a.state.cached(
            "uncertainty_refined", key, lambda: refine(cancel, progress)
        )
        return result

    tid = tasks(request).submit("bootstrap", body.target.get("feature", ""), job_cached)
    return JSONResponse({"task_id": tid, "status": "queued"}, status_code=202)


class RuleSearchBody(BaseModel):
    criterion: dict[str, Any] = {"name": "youden"}
    features: list[str] | None = None


@router.post("/rule-search", response_model=None)
def rule_search(body: RuleSearchBody, request: Request) -> Any:
    a = workspace(request).require()
    ds = a.dataset()
    names = body.features or list(ds.features)
    cols = [feature_index(ds, f) for f in names]
    res = a.split_result(ds)
    if res is None:
        tr, va = np.ones(len(ds.y), dtype=bool), None
    else:
        tr, va = res.mask(0), res.mask(1)
    name = body.criterion.get("name", "youden")
    if name not in CRITERIA:
        raise ApiError(
            422,
            "unknown_criterion",
            f"Unknown criterion {name!r}.",
            f"Choose one of: {', '.join(sorted(CRITERIA))}.",
        )
    spec = CriterionSpec(name, dict(body.criterion.get("params", {})))
    X, y = ds.X[tr][:, cols], ds.y[tr]
    Xv = None if va is None else ds.X[va][:, cols]
    yv = None if va is None else ds.y[va]

    def run(cancel: threading.Event, progress: Callable[[float], None]) -> dict[str, Any]:
        r = search_pairs(X, y, Xv, yv, names, spec, progress=progress, cancel=cancel)
        return {
            "criterion": r.criterion,
            "pairs_evaluated": r.pairs_evaluated,
            "candidates": [
                {
                    "rule": c.rule.text(),
                    "score": jsonable(c.score),
                    "train": jsonable(c.train),
                    "validation": jsonable(c.validation),
                }
                for c in r.candidates
            ],
            "part": "searched on Train" + ("" if va is None else ", checked on Validation"),
        }

    tid = tasks(request).submit("rule_search", ",".join(names), run)
    return JSONResponse({"task_id": tid, "status": "queued"}, status_code=202)


@router.get("/tasks/{task_id}")
def get_task(task_id: str, request: Request) -> dict[str, Any]:
    try:
        return tasks(request).get(task_id).to_json()
    except KeyError as e:
        raise ApiError(
            404, "unknown_task", f"There is no task {task_id!r}.", "Start the computation again."
        ) from e


@router.delete("/tasks/{task_id}")
def cancel_task(task_id: str, request: Request) -> dict[str, Any]:
    try:
        return tasks(request).cancel(task_id).to_json()
    except KeyError as e:
        raise ApiError(
            404, "unknown_task", f"There is no task {task_id!r}.", "Nothing to cancel."
        ) from e
