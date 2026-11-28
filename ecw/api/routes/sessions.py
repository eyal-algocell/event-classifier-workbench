"""Session endpoints (spec §10): the active session's summary, undo and redo."""

from __future__ import annotations

from typing import Any, Literal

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
        # what the stepper needs to mark steps done (spec §10.1)
        "has_mapping": cfg["mapping"] is not None,
        "n_models": len(cfg["models"]),
        "acknowledged": a.state.log["acknowledged_warnings"],
        "sandbox": a.sandbox,  # a walkthrough's practice session (spec §13.1)
    }


@router.get("/session")
def get_session(request: Request) -> dict[str, Any]:
    a = active(request)
    return {**session_summary(a), "config": a.state.config}


class AckBody(BaseModel):
    key: str
    about: str
    step: Literal["load", "profile", "single", "split", "combine", "report"]
    revision: int


@router.post("/warnings/ack")
def acknowledge_warning(body: AckBody, request: Request) -> dict[str, Any]:
    """Acknowledge a warning (spec §2: guided blocks until acknowledged); logged, not undoable."""
    ws = workspace(request)
    a = ws.require()
    known = {(w["key"], w["about"]) for w in a.state.log["acknowledged_warnings"]}
    if (body.key, body.about) not in known:
        entry = {"key": body.key, "about": body.about, "step": body.step}
        a.state.append_log("acknowledged_warnings", entry, revision=body.revision)
        ws.persist(a)
    return session_summary(a)


class ModeBody(BaseModel):
    mode: Literal["guided", "expert"]


@router.put("/session/mode")
def put_mode(body: ModeBody, request: Request) -> dict[str, Any]:
    """Guided/expert toggle (spec §2): saved with the session, never an undo step."""
    ws = workspace(request)
    a = ws.require()
    a.state.set_preference("ui_mode", body.mode)
    ws.persist(a)
    return session_summary(a)


@router.get("/sessions")
def list_sessions(request: Request) -> dict[str, Any]:
    ws = workspace(request)
    return {"sessions": [s for s in ws.store.list() if not s["sandbox"]]}


@router.post("/sessions/{session_id}/open")
def open_session(session_id: str, request: Request) -> dict[str, Any]:
    ws = workspace(request)
    ws.in_tutorial = False  # the user's own session: the walkthrough stops (resumable)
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
    return {"path": str(ws.store_for(a).root / a.id / "session.json"), "revision": a.state.revision}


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
