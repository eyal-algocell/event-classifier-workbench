"""Report endpoint (spec §3 ``/report``, §10.2, §11).

``POST /api/report {format, sections, notes, author}``: ``html`` and ``json`` answer with
the file; ``pdf`` and ``preview`` run as background tasks with progress (Chromium takes a
few seconds). A finished PDF is fetched once by its token and removed once sent; a job
fails, writing nothing, if the active session or its revision changed since the request
(the job reads the session through the routes). Without a committed operating
point there is nothing to report: 409 with the action "Set an operating point first".
The body has no field that could remove a caveat (unknown fields are refused).
"""

from __future__ import annotations

import base64
import datetime as dt
import re
import secrets
import threading
from collections.abc import Callable
from io import BytesIO
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict
from pypdf import PdfReader
from starlette.background import BackgroundTask

from ecw.api.deps import workspace
from ecw.api.errors import ApiError
from ecw.api.routes.uncertainty import tasks
from ecw.api.workspace import Active
from ecw.core.bootstrap import Cancelled
from ecw.core.exceptions import EcwError
from ecw.report.data import (
    OPTIONAL_SECTIONS,
    SECTION_KEYS,
    ReportData,
    ReportOptionError,
    ReportOptions,
    build_report_data,
)
from ecw.report.html import render_html
from ecw.report.json_report import render_json
from ecw.report.pdf import render_preview, render_report_pdf

router = APIRouter(prefix="/api")
_TOKEN = re.compile(r"^[0-9a-f]{32}\.pdf$")


class ReportBody(BaseModel):
    model_config = ConfigDict(extra="forbid")  # nothing here can drop a caveat

    format: Literal["html", "pdf", "json", "preview"]
    sections: list[str] = list(SECTION_KEYS)
    notes: dict[str, str] = {}
    author: str = ""


def _clock() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def _options(body: ReportBody) -> ReportOptions:
    unknown_notes = set(body.notes) - set(SECTION_KEYS)
    if unknown_notes:
        raise ApiError(
            422,
            "unknown_section",
            f"Notes name unknown report sections: {', '.join(sorted(unknown_notes))}.",
            f"Use: {', '.join(SECTION_KEYS)}.",
        )
    unknown = set(body.sections) - set(SECTION_KEYS)
    if unknown:
        raise ApiError(
            422,
            "unknown_section",
            f"Unknown report sections: {', '.join(sorted(unknown))}.",
            f"Use: {', '.join(SECTION_KEYS)}.",
        )
    try:
        return ReportOptions(
            author=body.author.strip(),
            sections_off=frozenset(OPTIONAL_SECTIONS - set(body.sections))
            | frozenset(set(SECTION_KEYS) - set(body.sections)),
            notes={k: v for k, v in body.notes.items() if v.strip()},
        )
    except ReportOptionError as e:
        raise ApiError(
            422,
            "section_required",
            f"Sections 1–3, 5, 8 and 10 are always included ({e}).",
            "Include summary, data, split, operating point, test log and reproducibility.",
        ) from e


def _require_operating_point(a: Active) -> None:
    if not a.state.config["features"]:
        raise ApiError(
            409,
            "no_operating_point",
            "There is no operating point to report yet.",
            "Set an operating point first",
        )


def _filename(a: Active, ext: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(a.doc["dataset"]["name"])).strip("_") or "report"
    return f"ecw_report_{stem}.{ext}"


def _reports_dir(request: Request, a: Active) -> Path:
    folder = Path(workspace(request).store_for(a).root) / a.id / "reports"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


@router.post("/report", response_model=None)
def report(body: ReportBody, request: Request) -> Any:
    a = workspace(request).require()
    _require_operating_point(a)
    options = _options(body)
    if body.format in ("html", "json"):
        data = build_report_data(request, options, _clock)
        if body.format == "html":
            return Response(
                render_html(data),
                media_type="text/html; charset=utf-8",
                headers={"content-disposition": f'attachment; filename="{_filename(a, "html")}"'},
            )
        return Response(
            render_json(data, request),
            media_type="application/json",
            headers={"content-disposition": f'attachment; filename="{_filename(a, "json")}"'},
        )
    folder = _reports_dir(request, a)
    name = _filename(a, "pdf")
    session_id, revision = a.id, a.state.revision

    def unchanged() -> None:
        """The job reads the active session through the routes: fail rather than report
        (or file into this session's folder) another session or a later revision."""
        now = workspace(request).require()
        if now.id != session_id or now.state.revision != revision:
            raise ReportStale()

    def job(cancel: threading.Event, progress: Callable[[float], None]) -> dict[str, Any]:
        progress(0.05)
        unchanged()
        data: ReportData = build_report_data(request, options, _clock)
        unchanged()
        progress(0.5)
        if body.format == "preview":
            images = render_preview(render_html(data), workdir=folder)
            return {
                "images": [
                    "data:image/png;base64," + base64.b64encode(png).decode("ascii")
                    for png in images
                ]
            }
        pdf = render_report_pdf(data, workdir=folder)
        if cancel.is_set():  # superseded: write nothing
            raise Cancelled()
        _sweep(folder)  # only the newest report waits for its download
        token = f"{secrets.token_hex(16)}.pdf"
        (folder / token).write_bytes(pdf)
        return {
            "file": token,
            "filename": name,
            "pages": len(PdfReader(BytesIO(pdf)).pages),
        }

    tid = tasks(request).submit(f"report-{body.format}", a.id, job)
    return JSONResponse({"task_id": tid, "status": "queued"}, status_code=202)


class ReportStale(EcwError):
    code = "session_changed"
    status = 409
    action = "Export the report again"

    def __init__(self) -> None:
        super().__init__("The session changed while the report was being built.")


def _sweep(folder: Path) -> None:
    for old in folder.glob("*.pdf"):
        if _TOKEN.fullmatch(old.name):
            old.unlink(missing_ok=True)


@router.get("/report/file/{token}", response_model=None)
def report_file(token: str, request: Request) -> Any:
    a = workspace(request).require()
    if not _TOKEN.fullmatch(token):
        raise ApiError(404, "unknown_report", "There is no such report file.", "Export it again.")
    path = _reports_dir(request, a) / token
    if not path.is_file():
        raise ApiError(404, "unknown_report", "There is no such report file.", "Export it again.")
    # fetched once: the confidential copy is removed as soon as it has been sent
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=_filename(a, "pdf"),
        background=BackgroundTask(path.unlink, missing_ok=True),
    )
