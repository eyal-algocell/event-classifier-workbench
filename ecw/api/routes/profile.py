"""Profile endpoints (spec §5.1): descriptive, on all data."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from ecw.api.deps import active, descriptive, feature_index
from ecw.api.jsonable import jsonable
from ecw.core.profile import correlation, distribution, feature_table, sort_rows, summary
from ecw.core.ranking import with_separation
from ecw.core.validate import excluded_from_ranking

router = APIRouter(prefix="/api/profile")


@router.get("")
def profile(request: Request) -> dict[str, Any]:
    a = active(request)
    ds = a.dataset()
    excluded = excluded_from_ranking(a.report())

    def build() -> dict[str, Any]:
        rows = sort_rows(with_separation(feature_table(ds, excluded), ds))
        return descriptive({"summary": jsonable(summary(ds)), "features": jsonable(rows)})

    out: dict[str, Any] = a.state.cached("profile", a.data_key(), build)
    return out


@router.get("/correlation")
def correlation_matrix(request: Request) -> dict[str, Any]:
    a = active(request)
    ds = a.dataset()
    out: dict[str, Any] = a.state.cached(
        "correlation", a.data_key(), lambda: descriptive(jsonable(correlation(ds)))
    )
    return out


@router.get("/feature/{name}")
def feature(name: str, request: Request) -> dict[str, Any]:
    a = active(request)
    ds = a.dataset()
    feature_index(ds, name)
    out: dict[str, Any] = a.state.cached(
        "distribution",
        {**a.data_key(), "feature": name},
        lambda: jsonable(distribution(ds, name)),
    )
    return out
