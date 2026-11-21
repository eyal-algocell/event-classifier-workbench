"""App factory and server entry point (spec §3). The server binds to 127.0.0.1 only."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ecw import __version__
from ecw.api import errors
from ecw.api.autosave import Autosaver
from ecw.api.routes import (
    analysis,
    catalog,
    dataset,
    models,
    profile,
    sessions,
    single,
    split,
    uncertainty,
)
from ecw.api.security import SecurityMiddleware
from ecw.api.session import SessionStore
from ecw.api.tasks import TaskManager
from ecw.api.workspace import Workspace
from ecw.core.io import Limits

LOOPBACK = "127.0.0.1"
DEFAULT_PORT = 8765


def create_app(*, limits: Limits | None = None) -> FastAPI:
    task_manager = TaskManager()
    ws = Workspace(SessionStore(), limits or Limits())
    saver = Autosaver(ws)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        saver.start()
        yield
        saver.stop()
        task_manager.shutdown()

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
    app.include_router(dataset.router)
    app.include_router(profile.router)
    app.include_router(single.router)
    app.include_router(sessions.router)
    app.include_router(split.router)
    app.include_router(models.router)
    app.include_router(uncertainty.router)
    app.include_router(analysis.router)
    app.include_router(catalog.router)
    app.state.tasks = task_manager
    errors.install(app, ws.store.home)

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
        return JSONResponse(data, status_code=response.status_code)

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
    uvicorn.Server(build_server_config(port)).run()
