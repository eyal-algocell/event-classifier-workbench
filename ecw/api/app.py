"""App factory and server entry point (spec §3). The server binds to 127.0.0.1 only."""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from ecw import __version__
from ecw.api import errors, testing
from ecw.api.autosave import Autosaver
from ecw.api.prefs import Prefs
from ecw.api.routes import (
    analysis,
    catalog,
    dataset,
    models,
    profile,
    report,
    sessions,
    single,
    split,
    tutorials,
    uncertainty,
)
from ecw.api.security import SecurityMiddleware
from ecw.api.session import SessionStore
from ecw.api.tasks import TaskManager
from ecw.api.workspace import Workspace
from ecw.core.io import Limits
from ecw.report.pdf import shutdown_renderers

LOOPBACK = "127.0.0.1"
PLACEHOLDER = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Event Classifier Workbench</title></head>
<body><p>ECW is running, but the interface has not been built. Run
<code>nox -s frontend</code>, then restart <code>ecw serve</code>.</p></body></html>
"""
DEFAULT_PORT = 8765


def create_app(*, limits: Limits | None = None, tutorials_dir: Path | None = None) -> FastAPI:
    """``tutorials_dir`` replaces the shipped tutorials (unit tests). A server started with
    ``ECW_TEST_MODE=1`` also serves the tutorials in ``ECW_TUTORIALS_EXTRA`` (E2E
    fixtures); a normal server never does."""
    task_manager = TaskManager()
    ws = Workspace(SessionStore(), limits or Limits())
    extra = os.environ.get("ECW_TUTORIALS_EXTRA") if testing.enabled() else None
    prefs = Prefs(ws.store.home)
    tutorials.install(ws, prefs)
    saver = Autosaver(ws)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        saver.start()
        yield
        saver.stop()
        task_manager.shutdown()
        shutdown_renderers()  # the PDF browser and its temp folder in ECW_HOME

    app = FastAPI(
        lifespan=lifespan,
        title="Event Classifier Workbench",
        version=__version__,
        docs_url=None,  # no CDN-hosted Swagger UI (offline, no external assets)
        redoc_url=None,
        openapi_url=None,
    )

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "version": __version__}

    app.state.workspace = ws
    app.state.uncertainty_live = uncertainty.Supersede()
    app.state.prefs = prefs
    app.state.tutorials_dir = tutorials_dir
    app.state.tutorials_extra = Path(extra) if extra else None
    app.include_router(dataset.router)
    app.include_router(profile.router)
    app.include_router(single.router)
    app.include_router(sessions.router)
    app.include_router(split.router)
    app.include_router(models.router)
    app.include_router(uncertainty.router)
    app.include_router(analysis.router)
    app.include_router(catalog.router)
    app.include_router(report.router)
    app.include_router(tutorials.router)
    app.state.tasks = task_manager
    errors.install(app, ws.store.home)
    if testing.enabled():
        testing.install(app)

    @app.middleware("http")
    async def report_save_failure(request: Request, call_next: Any) -> Any:
        response = await call_next(request)
        if request.method == "GET" or ws.save_error is None:
            return response
        if not response.headers.get("content-type", "").startswith("application/json"):
            return response
        body = b"".join([chunk async for chunk in response.body_iterator])
        data = json.loads(body)
        if isinstance(data, dict):
            data["save_failed"] = ws.save_error
        headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
        return JSONResponse(data, status_code=response.status_code, headers=headers)

    static = Path(__file__).parent / "static"
    if (static / "index.html").is_file():
        # only /assets/* and / are static, so /api/* can never be shadowed
        if (static / "assets").is_dir():
            app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

        @app.get("/", response_class=FileResponse)
        def index() -> FileResponse:
            return FileResponse(static / "index.html", media_type="text/html")
    else:

        @app.get("/", response_class=HTMLResponse)
        def placeholder() -> str:
            return PLACEHOLDER

    app.add_middleware(SecurityMiddleware)
    return app


def build_server_config(port: int = DEFAULT_PORT) -> uvicorn.Config:
    return uvicorn.Config(
        create_app,
        factory=True,
        host=LOOPBACK,
        port=port,
        log_level="warning",
        proxy_headers=False,  # never trust X-Forwarded-For: the client address must be real
        server_header=False,
    )


def serve(*, host: str = LOOPBACK, port: int = DEFAULT_PORT) -> None:
    if host != LOOPBACK:
        raise ValueError("ECW binds to 127.0.0.1 only")
    from ecw.api.server import serve_main

    serve_main(port, open_browser=False)
