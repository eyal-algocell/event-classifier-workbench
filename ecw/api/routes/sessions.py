"""Session endpoints (spec §10): the active session's summary, undo and redo."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from ecw.api.deps import active
from ecw.api.workspace import Active

router = APIRouter(prefix="/api")


def session_summary(a: Active) -> dict[str, Any]:
    cfg = a.state.config
    return {
        "session_id": a.id,
        "dataset_name": a.doc["dataset"]["name"],
        "rows": a.doc["dataset"].get("rows"),
        "split_version": cfg["split"]["active_version"],
        "seed": cfg["seed"],
        "mode": cfg["ui_mode"],
        "revision": a.state.revision,
        "can_undo": a.state.can_undo,
        "can_redo": a.state.can_redo,
    }


@router.get("/session")
def get_session(request: Request) -> dict[str, Any]:
    return session_summary(active(request))
