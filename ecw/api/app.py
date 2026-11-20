"""App factory and server entry point (spec §3). The server binds to 127.0.0.1 only."""

from __future__ import annotations

from typing import Any

import uvicorn
from fastapi import FastAPI

from ecw import __version__
from ecw.api.security import SecurityMiddleware

LOOPBACK = "127.0.0.1"
DEFAULT_PORT = 8765


def create_app() -> FastAPI:
    app = FastAPI(
        title="Event Classifier Workbench",
        version=__version__,
        docs_url=None,  # no CDN-hosted Swagger UI (offline, no external assets)
        redoc_url=None,
        openapi_url=None,
    )

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "version": __version__}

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
