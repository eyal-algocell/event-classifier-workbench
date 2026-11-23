"""Test-only server flags (M9-T22): delay, fail or corrupt API responses so the UI's
loading and error states (and its error boundary) can be exercised against the real
server. Installed only when the server starts with ``ECW_TEST_MODE=1``; a normal
``ecw serve`` has neither the route nor the middleware.
"""

from __future__ import annotations

import asyncio
import os
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ecw.api.errors import envelope


def enabled() -> bool:
    return os.environ.get("ECW_TEST_MODE") == "1"


class Flags(BaseModel):
    delay_ms: int = 0
    fail: list[str] = []  # path prefixes that answer with an error envelope
    corrupt: list[str] = []  # path prefixes that answer 200 with an unexpected body


def install(app: FastAPI) -> None:
    state: dict[str, Any] = {"flags": Flags()}

    @app.post("/api/_test/flags")
    def set_flags(flags: Flags) -> dict[str, Any]:
        state["flags"] = flags
        return flags.model_dump()

    @app.middleware("http")
    async def apply_flags(request: Request, call_next: Any) -> Any:
        path = request.url.path
        flags: Flags = state["flags"]
        if path.startswith("/api/") and not path.startswith("/api/_test"):
            if flags.delay_ms:
                await asyncio.sleep(flags.delay_ms / 1000)
            if any(path.startswith(p) for p in flags.fail):
                return JSONResponse(
                    envelope(
                        "test_failure",
                        "The server could not complete this request.",
                        "Retry; if it keeps failing, save your session.",
                    ),
                    status_code=503,
                )
            if any(path.startswith(p) for p in flags.corrupt):
                return JSONResponse({"unexpected": True})
        return await call_next(request)
