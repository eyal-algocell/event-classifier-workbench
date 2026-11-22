"""Session endpoints (spec §10): the active session's summary, undo and redo."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel

from ecw.api.deps import active, workspace
from ecw.api.errors import ApiError
from ecw.api.routes.dataset import dataset_response
from ecw.api.session import SessionTooNew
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


@router.get("/sessions")
def list_sessions(request: Request) -> dict[str, Any]:
    ws = workspace(request)
    return {"sessions": [s for s in ws.store.list() if not s["sandbox"]]}


@router.post("/sessions/{session_id}/open")
def open_session(session_id: str, request: Request) -> dict[str, Any]:
    ws = workspace(request)
    try:
        a = ws.open_existing(session_id)
    except KeyError as e:
        raise ApiError(
            404,
            "unknown_session",
            f"There is no session {session_id!r}.",
            "Pick a session from the recent list.",
        ) from e
    except SessionTooNew as e:
        raise ApiError(409, "session_too_new", str(e), "Update ECW, then open it again.") from e
    out = dataset_response(a)
    out["notice"] = a.doc.get("_notice")
    out["session"] = session_summary(a)
    return out


@router.post("/session/save")
def save_session(request: Request) -> dict[str, Any]:
    ws = workspace(request)
    a = ws.require()
    ws.persist(a)
    if ws.save_error:
        raise ApiError(507, "save_failed", ws.save_error["message"], ws.save_error["action"])
    return {"path": str(ws.store.root / a.id / "session.json"), "revision": a.state.revision}


class RevisionBody(BaseModel):
    revision: int


def _step(request: Request, body: RevisionBody, op: str) -> dict[str, Any]:
    ws = workspace(request)
    a = ws.require()
    try:
        getattr(a.state, op)(revision=body.revision)
    except LookupError as e:
        raise ApiError(
            409, f"nothing_to_{op}", f"There is nothing to {op}.", "Make a change first."
        ) from e
    ws.persist(a)
    return session_summary(a)


@router.post("/session/undo")
def undo(body: RevisionBody, request: Request) -> dict[str, Any]:
    return _step(request, body, "undo")


@router.post("/session/redo")
def redo(body: RevisionBody, request: Request) -> dict[str, Any]:
    return _step(request, body, "redo")


class SeedBody(BaseModel):
    seed: int
    revision: int


@router.put("/seed")
def put_seed(body: SeedBody, request: Request) -> dict[str, Any]:
    """The session seed behind every split and resample (spec §3); undoable."""
    ws = workspace(request)
    a = ws.require()
    if not 0 <= body.seed < 2**63:
        raise ApiError(
            422,
            "invalid_seed",
            "The seed must be a whole number from 0 up.",
            "Enter a non-negative whole number.",
        )
    a.state.commit({"seed": body.seed}, revision=body.revision)
    ws.persist(a)
    return session_summary(a)


class SettingsBody(BaseModel):
    revision: int
    target_fpr: float | None = None
    deployment_prevalence: float | None = None


@router.put("/settings")
def put_settings(body: SettingsBody, request: Request) -> dict[str, Any]:
    """Target false-alarm rate and expected deployment prevalence (spec §5.2, §5.3)."""
    ws = workspace(request)
    a = ws.require()
    changes: dict[str, Any] = {}
    for name, v in (
        ("target_fpr", body.target_fpr),
        ("deployment_prevalence", body.deployment_prevalence),
    ):
        if name not in body.model_fields_set:
            continue
        if v is not None and not 0.0 < v < 1.0:
            raise ApiError(
                422,
                "invalid_setting",
                f"{name} must be between 0 and 1.",
                "Enter a rate between 0% and 100%.",
            )
        changes[name] = v
    a.state.commit(changes, revision=body.revision)
    ws.persist(a)
    return session_summary(a)
