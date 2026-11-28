"""Walkthrough endpoints (spec §13.1; M11-T03).

A tutorial runs in a sandbox session (``<ECW_HOME>/sandbox``), never listed with the
user's own. Progress (tutorial, step, mode, sandbox session) is saved in ``prefs.json``
after every step, so a run resumes where it stopped, even after a restart. The server
decides when a step is done: its ``expect`` predicates and its checkpoint answer are
checked against a read-only view of the session, built here from the same functions the
screens call.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel

from ecw.api.deps import workspace
from ecw.api.errors import ApiError
from ecw.api.prefs import Prefs
from ecw.api.routes.dataset import open_synthetic
from ecw.api.routes.models import models_payload
from ecw.api.routes.sessions import session_summary
from ecw.api.routes.single import operating_point, ranking_rows
from ecw.api.routes.uncertainty import interactive_uncertainty, refined_if_done
from ecw.api.workspace import Active, Workspace
from ecw.core.validate import Severity, pr_promoted
from ecw.tutorials.loader import CORE_IDS, Tutorial, TutorialError, load_all
from ecw.tutorials.predicates import check_answer, evaluate, resolve

router = APIRouter(prefix="/api")

Mode = Literal["show_me", "let_me"]


class Ui(BaseModel):
    """What only the screen knows: where the user is and which feature is open."""

    screen: str | None = None
    feature: str | None = None


def _prefs(request: Request) -> Prefs:
    prefs: Prefs = request.app.state.prefs
    return prefs


def _tutorials(request: Request) -> dict[str, Tutorial]:
    directory: Path | None = request.app.state.tutorials_dir
    extra: Path | None = request.app.state.tutorials_extra
    try:
        found = load_all(directory)
        if extra is not None:
            for tid, t in load_all(extra).items():
                if tid in found:  # a fixture may add a tutorial, never replace one
                    raise TutorialError(f"{tid} (extra)", None, "the id of a shipped tutorial")
                found[tid] = t
        return found
    except TutorialError as e:
        raise ApiError(
            500,
            "tutorial_invalid",
            f"A tutorial file is invalid: {e}.",
            "Fix the named file and step, then reload.",
        ) from e


def _tutorial(request: Request, tid: str) -> Tutorial:
    found = _tutorials(request).get(tid)
    if found is None:
        raise ApiError(
            404,
            "unknown_tutorial",
            f"There is no tutorial {tid!r}.",
            "Choose a tutorial from the list on Home.",
        )
    return found


def _content(t: Tutorial) -> dict[str, Any]:
    return {**t.model_dump(mode="json", by_alias=True), "core": t.id in CORE_IDS}


# --- the read-only view predicates are checked against --------------------------------


def _view_dataset(a: Active) -> dict[str, Any]:
    return {
        "id": a.doc["dataset"]["name"],
        "rows": a.doc["dataset"].get("rows"),
        "mapped": a.state.config["mapping"] is not None,
    }


def _view_ranking(a: Active) -> list[dict[str, Any]] | None:
    try:
        _, rows, _ = ranking_rows(a)
    except ApiError:
        return None  # no analysable dataset yet
    return [
        {"feature": r["feature"], "auc": r["auc_corrected"], "direction": r["direction"]}
        for r in rows
    ]


def _view_threshold(a: Active, feature: str | None) -> dict[str, Any] | None:
    if feature is None:
        return None
    try:
        op = operating_point(a, feature)
    except (ApiError, KeyError):
        return None
    out: dict[str, Any] = {
        "feature": feature,
        "form": op.get("form", "threshold"),
        "criterion": op["criterion"],
        "value": op["threshold"],
        "metrics": {m["key"]: m["value"] for m in op["metrics"]},
        "validation": {m["key"]: m["value"] for m in (op.get("parts") or {}).get("Validation", [])}
        or None,
        "counts": op["confusion"]["counts"],
        "band": None,
    }
    m = out["metrics"]
    if m.get("fpr") is not None and m.get("tpr") is not None:
        # the same rounding as the confusion-matrix sentence (operating_point_sentence)
        out["false_alarms_per_1000"] = round(m["fpr"] * 1000)
        out["caught_per_100"] = round(m["tpr"] * 100)
    c = out["counts"]
    total = c["tp"] + c["fp"] + c["fn"] + c["tn"]
    out["pr_promoted"] = bool(total) and pr_promoted((c["tp"] + c["fn"]) / total)
    out["accuracy_trap"] = any(w["key"] == "accuracy_trap" for w in op.get("warnings", []))
    if op.get("form") == "band":
        out["band"] = {"mode": op["mode"], "a": op["a"], "b": op["b"]}
    dep = op.get("deployment") or {}
    if dep.get("precision") is not None:
        out["metrics"]["precision_deployment"] = dep["precision"]
    return out


def _view_stability(a: Active, feature: str | None) -> dict[str, Any] | None:
    """The stability panel's verdict and 95% threshold range: the refined (B = 2,000)
    result once Refine has run, as the panel then shows, else B = 200."""
    if feature is None:
        return None
    try:
        st = (refined_if_done(a, feature) or interactive_uncertainty(a, feature))["stability"]
    except (ApiError, KeyError):
        return None
    low, high = st["threshold_range"]
    return {"verdict": st["verdict"], "low": low, "high": high}


def _models(a: Active) -> dict[str, Any] | None:
    if not a.state.config["models"] and a.state.config["split"]["active_version"] is None:
        return None
    try:
        return models_payload(a)
    except ApiError:
        return None


def _view_models(a: Active) -> list[dict[str, Any]]:
    payload = _models(a)
    out = []
    for m in payload["models"] if payload else []:
        main = [t for t in m.get("terms", []) if t["kind"] == "linear"]
        out.append(
            {
                "name": m["name"],
                "family": m["family"],
                "negative_features": [t["features"][0] for t in main if t["coef"] < 0],
                "warnings": [w["key"] for w in m["warnings"]],
            }
        )
    return out


def _view_comparison(a: Active) -> dict[str, Any] | None:
    """The best model against the best single feature, as the verdict line states it."""
    payload = _models(a)
    cmp = payload.get("comparison") if payload else None
    if not cmp:
        return None
    rows = [r for r in cmp["rows"] if r.get("delta_tpr") is not None]
    if not rows:
        return {"verdict": cmp["verdict"], "significant": None, "gain_per_100": None}
    best = max(rows, key=lambda r: r["delta_tpr"])
    lo, hi = best["delta_tpr_ci"]
    return {
        "verdict": cmp["verdict"],
        "significant": not lo <= 0.0 <= hi,
        "gain_per_100": round(best["delta_tpr"] * 100),
    }


def _view_test_log(a: Active) -> dict[str, Any]:
    entries = a.state.log["test_evaluations"]
    out: dict[str, Any] = {"count": len(entries), "tpr": None, "fpr": None}
    if entries:
        m = {c["key"]: c["value"] for c in entries[-1]["results"]["metrics"]}
        out["tpr"], out["fpr"] = m.get("tpr"), m.get("fpr")
    return out


def _view_split(a: Active) -> dict[str, Any]:
    number = a.state.config["split"]["active_version"]
    mode = None if number is None else a.split_config(number)["mode"]
    return {"confirmed": number is not None, "mode": mode}


def _view_findings(a: Active) -> dict[str, Any] | None:
    if a.table is None and a.read_error is None:
        return None
    findings = a.findings()
    acked = {
        (w["key"], w["about"])
        for w in a.state.log["acknowledged_warnings"]
        if w.get("step") == "load"
    }
    open_ = [
        f
        for f in findings
        if f.severity == Severity.ERROR
        or (f.severity == Severity.WARNING and (f.rule, ",".join(f.columns)) not in acked)
    ]
    rows = {f.rule: f.rows for f in findings}
    sentinels = a.state.config["handling"].get("sentinel_is_missing") or {}
    return {
        "unresolved": len(open_),
        "missing_label_rows": rows.get("V4", 0),
        "duplicate_rows": rows.get("V10", 0),
        "placeholders_missing": sum(1 for v in sentinels.values() if v),
    }


def build_view(a: Active, ui: Ui, roots: set[str] | None = None) -> dict[str, Any]:
    """The tutorial view (``ecw.tutorials.predicates.VIEW_SCHEMA``). Only the roots asked
    for are computed; None asks for all of them."""
    builders: dict[str, Any] = {
        "screen": lambda: ui.screen,
        "mode": lambda: a.state.config["ui_mode"],
        "dataset": lambda: _view_dataset(a),
        "ranking": lambda: _view_ranking(a),
        "feature": lambda: ui.feature,
        "threshold": lambda: _view_threshold(a, ui.feature),
        "prevalence": lambda: a.state.config["deployment_prevalence"],
        "split": lambda: _view_split(a),
        "stability": lambda: _view_stability(a, ui.feature),
        "test_log": lambda: _view_test_log(a),
        "models": lambda: _view_models(a),
        "comparison": lambda: _view_comparison(a),
        "findings": lambda: _view_findings(a),
    }
    wanted = set(builders) if roots is None else roots & set(builders)
    return {k: builders[k]() for k in sorted(wanted)}


def _roots(paths: list[str]) -> set[str]:
    return {p.split(".", 1)[0].split("[", 1)[0] for p in paths}


# --- routes ---------------------------------------------------------------------------


@router.get("/tutorials")
def list_tutorials(request: Request) -> dict[str, Any]:
    prefs = _prefs(request).load()
    done = set(prefs["completed"])
    rows = [
        {
            "id": t.id,
            "title": t.title,
            "minutes": t.minutes,
            "datasets": t.datasets,
            "core": t.id in CORE_IDS,
            "completed": t.id in done,
        }
        for t in sorted(_tutorials(request).values(), key=lambda t: (len(t.id), t.id))
    ]
    return {
        "tutorials": rows,
        "first_launch": not prefs["first_launch_done"],
        "progress": prefs["progress"],
    }


@router.get("/tutorials/view")
def view(request: Request, feature: str | None = None, screen: str | None = None) -> Any:
    """The state a tutorial step is checked against (for authors and the E2E runner)."""
    return build_view(workspace(request).require(), Ui(screen=screen, feature=feature))


@router.get("/tutorials/{tid}")
def get_tutorial(tid: str, request: Request) -> dict[str, Any]:
    return _content(_tutorial(request, tid))


class StartBody(BaseModel):
    mode: Mode = "show_me"


def _enter(ws: Workspace, prefs: Prefs) -> None:
    """Remember the user's own session before switching to a sandbox one."""
    if ws.active is not None and not ws.active.sandbox:
        prefs.update(return_to=ws.active.id)
    ws.in_tutorial = True


def _run(request: Request, t: Tutorial, a: Active) -> dict[str, Any]:
    return {
        "progress": _prefs(request).load()["progress"],
        "tutorial": _content(t),
        "session": session_summary(a),
    }


@router.post("/tutorials/{tid}/start")
def start(tid: str, body: StartBody, request: Request) -> dict[str, Any]:
    t = _tutorial(request, tid)
    ws, prefs = workspace(request), _prefs(request)
    _enter(ws, prefs)
    # a new run: the practice sessions of earlier runs are not needed any more
    if ws.active is not None and ws.active.sandbox:
        ws.active = None
    for old in ws.sandbox_store.ids():
        ws.sandbox_store.delete(old)
    prefs.update(
        progress={"id": t.id, "step": 0, "mode": body.mode, "session_id": None, "screen": "load"}
    )
    try:
        a = open_synthetic(ws, t.datasets[0])  # records the sandbox session in progress
    except Exception as e:  # no half-started run: back to where the user was
        prefs.update(progress=None)
        _leave(ws, prefs)
        raise ApiError(
            500,
            "start_failed",
            f"The walkthrough {t.id} could not start: {e}.",
            "Check the tutorial file's datasets, then start it again from Home.",
        ) from e
    return _run(request, t, a)


@router.post("/tutorials/resume")
def resume(request: Request) -> dict[str, Any]:
    ws, prefs = workspace(request), _prefs(request)
    progress = prefs.load()["progress"]
    if progress is None:
        raise ApiError(
            404, "no_progress", "There is no walkthrough to resume.", "Start one from Home."
        )
    t = _tutorial(request, progress["id"])
    _enter(ws, prefs)
    try:
        a = ws.open_existing(progress["session_id"], sandbox=True)
    except KeyError as e:
        ws.in_tutorial = False
        raise ApiError(
            409,
            "sandbox_missing",
            "The walkthrough's practice session is gone.",
            f"Start {t.id} again from Home.",
        ) from e
    return _run(request, t, a)


def _leave(ws: Workspace, prefs: Prefs) -> None:
    """Out of the sandbox: the user's own session comes back (or none)."""
    ws.in_tutorial = False
    back = prefs.load()["return_to"]
    ws.active = None
    if back is not None:
        try:
            ws.open_existing(back)
        except KeyError:
            prefs.update(return_to=None)


@router.post("/tutorials/pause")
def pause(request: Request) -> dict[str, Any]:
    """Leave the walkthrough (Esc): progress is kept; the user's own session comes back."""
    ws, prefs = workspace(request), _prefs(request)
    _leave(ws, prefs)
    return {
        "progress": prefs.load()["progress"],
        "session": None if ws.active is None else session_summary(ws.active),
    }


class CheckBody(BaseModel):
    step: int
    answer: str | None = None
    mode: Mode | None = None
    # "Show me" on a checkpoint: the app gives the answer (and the step counts as answered)
    show_me: bool = False
    ui: Ui = Ui()


@router.post("/tutorials/check")
def check(body: CheckBody, request: Request) -> dict[str, Any]:
    """Whether the current step is done; if so, the run moves to the next step."""
    ws, prefs = workspace(request), _prefs(request)
    progress = prefs.load()["progress"]
    a = ws.active
    if progress is None or not ws.in_tutorial or a is None or not a.sandbox:
        raise ApiError(
            409, "no_tutorial", "No walkthrough is running.", "Start or resume one from Home."
        )
    if body.step != progress["step"]:
        raise ApiError(
            409,
            "stale_step",
            f"The walkthrough is at step {progress['step'] + 1}, not {body.step + 1}.",
            "Reload the page to continue from the current step.",
        )
    t = _tutorial(request, progress["id"])
    step = t.steps[body.step]
    cp = step.checkpoint
    paths = [p.path for p in step.expect]
    if cp is not None and cp.answer.path is not None:
        paths.append(cp.answer.path)
    v = build_view(a, body.ui, _roots(paths))
    results = [{"path": p.path, "ok": evaluate(p, v)} for p in step.expect]
    checkpoint = None
    if cp is not None and body.show_me:
        expected = resolve(v, cp.answer.path) if cp.answer.path is not None else cp.answer.equals
        checkpoint = {"correct": True, "hint": None, "answer": expected}
    elif cp is not None:
        correct = body.answer is not None and check_answer(cp.answer, body.answer, v)
        checkpoint = {"correct": correct, "hint": None if correct else cp.hint}
    passed = all(r["ok"] for r in results) and (checkpoint is None or checkpoint["correct"])
    outcome: dict[str, Any] = {"completed": False, "progress": progress}

    def advance(p: dict[str, Any]) -> dict[str, Any]:
        """Under the prefs lock: two checks of the same step cannot both advance it."""
        cur = p["progress"]
        if cur is None or cur["id"] != t.id or cur["step"] != body.step:
            outcome["progress"] = cur
            return {}
        cur = {**cur}
        if body.mode is not None:
            cur["mode"] = body.mode
        if body.ui.screen is not None:
            cur["screen"] = body.ui.screen  # resume returns to this screen
        if passed:
            cur["step"] += 1
            if cur["step"] >= len(t.steps):
                outcome["completed"], outcome["progress"] = True, None
                done = p["completed"]
                return {"completed": done if t.id in done else [*done, t.id], "progress": None}
        outcome["progress"] = cur
        return {"progress": cur}

    prefs.modify(advance)
    out: dict[str, Any] = {
        "passed": passed,
        "expect": results,
        "checkpoint": checkpoint,
        "progress": outcome["progress"],
        "completed": outcome["completed"],
    }
    if outcome["completed"]:
        # finished: back to the user's own session, as after a pause
        _leave(ws, prefs)
        out["session"] = None if ws.active is None else session_summary(ws.active)
    return out


class OfferBody(BaseModel):
    accepted: bool


@router.post("/tutorials/offer")
def answer_offer(body: OfferBody, request: Request) -> dict[str, Any]:
    """The first-launch offer was answered either way: do not offer it again."""
    _prefs(request).update(first_launch_done=True)
    return {"first_launch": False, "accepted": body.accepted}


def install(ws: Workspace, prefs: Prefs) -> None:
    """Record a sandbox session opened during a run (a later stage's dataset)."""

    def opened(a: Active) -> None:
        progress = prefs.load()["progress"]
        if progress is not None:
            prefs.update(progress={**progress, "session_id": a.id})

    ws.on_sandbox_open = opened
