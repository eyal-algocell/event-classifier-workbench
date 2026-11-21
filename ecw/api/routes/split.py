"""Split endpoint (spec §7): preview, confirm, versions."""

from __future__ import annotations

from typing import Any

import numpy as np
from fastapi import APIRouter, Request
from pydantic import BaseModel

from ecw.api.deps import feature_index, workspace
from ecw.api.errors import ApiError
from ecw.api.jsonable import jsonable
from ecw.core.split import (
    GroupColumnRequired,
    NotInThisVersion,
    SplitConfig,
    SplitMode,
    part_histograms,
    part_summary,
)
from ecw.core.split_checks import run_checks

router = APIRouter(prefix="/api")


class SplitBody(BaseModel):
    mode: str = "stratified"
    proportions: list[float] | None = None
    dividers: list[float] | None = None
    seed: int | None = None
    k: int | None = None
    feature: str | None = None
    preview: bool = False
    confirm: bool = False
    revision: int | None = None


def _config(body: SplitBody, default_seed: int) -> SplitConfig:
    try:
        mode = SplitMode(body.mode)
    except ValueError as e:
        raise ApiError(
            422,
            "unknown_mode",
            f"Unknown split mode {body.mode!r}.",
            "Use stratified, random or grouped.",
        ) from e
    seed = default_seed if body.seed is None else body.seed
    try:
        if body.dividers is not None:
            if len(body.dividers) != 2:
                raise ValueError("send two divider positions")
            return SplitConfig.from_dividers(*body.dividers, mode=mode, seed=seed, k=body.k)
        t, v, te = body.proportions or (60, 20, 20)
        return SplitConfig(mode, t, v, te, seed, body.k)
    except ValueError as e:
        raise ApiError(
            422,
            "invalid_split",
            f"Invalid split: {e}.",
            "Give three positive shares that add up to 100.",
        ) from e


class _Lock:
    """The session's test log seen as a TestLock for SplitHistory's replace rule."""

    def __init__(self, evaluations: list[dict[str, Any]]) -> None:
        self.evaluations = evaluations

    def for_version(self, version: int) -> list[dict[str, Any]]:
        return [e for e in self.evaluations if e.get("split_version") == version]


@router.post("/split")
def post_split(body: SplitBody, request: Request) -> dict[str, Any]:
    ws = workspace(request)
    a = ws.require()
    ds = a.dataset()
    cfg = _config(body, a.state.config["seed"])
    try:
        res = a.run_split(ds, cfg)
    except NotInThisVersion as e:
        raise ApiError(
            422, "not_in_this_version", str(e), "Use a stratified, random or grouped split."
        ) from e
    except GroupColumnRequired as e:
        raise ApiError(
            422,
            "group_column_required",
            "A grouped split needs a group column.",
            "Map a group column (e.g. clip or drive ID) on the Load screen.",
        ) from e
    except ValueError as e:
        raise ApiError(
            422,
            "invalid_split",
            f"Invalid split: {e}.",
            "Adjust the shares or the number of folds.",
        ) from e
    feature = body.feature
    if feature is None:
        feature = ds.features[0] if ds.features else None
    out: dict[str, Any] = {"config": cfg.to_json()}
    out["parts"] = jsonable(part_summary(res, ds.y))
    if feature is not None:
        j = feature_index(ds, feature)
        out["feature"] = feature
        out["histograms"] = jsonable(part_histograms(res, ds.X[:, j], ds.y))
    out["checks"] = jsonable(
        run_checks(res.assignment, ds.y, ds.X, list(ds.features), a.groups(ds))
    )
    if body.confirm:
        if body.revision is None:
            raise ApiError(
                422,
                "invalid_request",
                "Confirming a split needs the revision.",
                "Send the session revision you last saw.",
            )
        versions = a.split_versions()
        number = max((e["number"] for e in a.state.log["split_versions"]), default=0) + 1
        current = a.state.config["split"]["active_version"]
        lock = _Lock(a.state.log["test_evaluations"])
        replaceable = (
            current is not None
            and versions
            and versions[-1]["number"] == current
            and not lock.for_version(current)
        )
        a.state.commit(
            {"split": {"config": cfg.to_json(), "active_version": number}}, revision=body.revision
        )
        a.state.append_log(
            "split_versions",
            {
                "number": number,
                "config": cfg.to_json(),
                "replaces": current if replaceable else None,
            },
            revision=a.state.revision,
        )
        ws.persist(a)
        out["version"] = number
    out["versions"] = a.split_versions()
    out["active_version"] = a.state.config["split"]["active_version"]
    out["revision"] = a.state.revision
    out["blocks_fit"] = bool(np.any([c["status"] == "error" for c in out["checks"]]))
    return out
