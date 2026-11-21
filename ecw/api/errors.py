"""Error envelope (spec §15): every non-2xx body is ``{error: {code, message, action}}``."""

from __future__ import annotations

import datetime as dt
import traceback
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from ecw.api.state import StaleRevision
from ecw.core.exceptions import EcwError


def envelope(code: str, message: str, action: str) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "action": action}}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, action: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message, self.action = status, code, message, action


class NoSession(ApiError):
    def __init__(self) -> None:
        super().__init__(
            409, "no_session", "No dataset is loaded.", "Load a file or a synthetic dataset first."
        )


_HTTP_ACTIONS = {
    404: ("not_found", "Check the address; this page or item does not exist."),
    405: ("method_not_allowed", "This action is not available here."),
}


def write_log(home: Path, request: Request, exc: BaseException) -> Path:
    """Append the traceback to ``<ECW_HOME>/logs/ecw.log`` (never sent to the client)."""
    logs = home / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    path = logs / "ecw.log"
    stamp = dt.datetime.now(dt.UTC).isoformat()
    text = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"--- {stamp} {request.method} {request.url.path}\n{text}\n")
    return path


def install(app: FastAPI, home: Path) -> None:
    @app.exception_handler(EcwError)
    async def _ecw(_: Request, e: EcwError) -> JSONResponse:
        action = getattr(e, "action", "") or type(e).action
        return JSONResponse(
            envelope(type(e).code, str(e) or type(e).code, action), status_code=type(e).status
        )

    @app.exception_handler(Exception)
    async def _internal(request: Request, e: Exception) -> JSONResponse:
        try:
            path: Path | str = write_log(home, request, e)
        except OSError:
            path = home / "logs" / "ecw.log"
        return JSONResponse(
            envelope(
                "internal",
                "Something went wrong inside ECW; your data was not changed by this error.",
                f"Save your session and report this with the log file at {path}.",
            ),
            status_code=500,
        )

    @app.exception_handler(ApiError)
    async def _api(_: Request, e: ApiError) -> JSONResponse:
        return JSONResponse(envelope(e.code, e.message, e.action), status_code=e.status)

    @app.exception_handler(StaleRevision)
    async def _stale(_: Request, e: StaleRevision) -> JSONResponse:
        return JSONResponse(envelope(e.code, str(e), e.action), status_code=e.status)

    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, e: RequestValidationError) -> JSONResponse:
        first = e.errors()[0] if e.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", ()) if p != "body")
        msg = f"Invalid request: {where or 'body'}: {first.get('msg', 'invalid value')}."
        return JSONResponse(
            envelope("invalid_request", msg, "Correct the highlighted value and try again."),
            status_code=422,
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, e: StarletteHTTPException) -> JSONResponse:
        code, action = _HTTP_ACTIONS.get(e.status_code, ("http_error", "Try again."))
        return JSONResponse(envelope(code, str(e.detail), action), status_code=e.status_code)
