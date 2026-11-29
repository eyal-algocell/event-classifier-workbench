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
from fastapi.responses import HTMLResponse, JSONResponse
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

    @app.get("/api/_test/security")
    def security_record() -> dict[str, Any]:
        """What this server tried to reach: the network guard's blocked attempts and the
        PDF renderer's blocked requests (both must stay empty)."""
        from ecw import _netguard
        from ecw.report.pdf import blocked_requests

        return {"netguard": _netguard.attempts(), "pdf_blocked": blocked_requests()}

    @app.post("/api/_test/outbound")
    def try_outbound() -> dict[str, Any]:
        """Deliberately try to reach another host (TEST-NET-3, never routed), so the
        security suite can show the guard catches and logs it. Refused unless the guard
        is installed, so even test mode never sends a packet."""
        import socket

        from ecw import _netguard

        if not _netguard.installed():
            return {"blocked": False, "error": "netguard not installed; nothing attempted"}

        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(1.0)
        try:
            s.connect(("203.0.113.7", 80))
        except Exception as e:  # the guard raises before any packet; anything else too
            return {"blocked": True, "error": type(e).__name__}
        finally:
            s.close()
        return {"blocked": False}

    @app.get("/api/_test/csp-probe", response_class=HTMLResponse)
    def csp_probe() -> str:
        """A page that tries to load an image from another host: the app's CSP must block
        it and the browser must report it (the CSP check can fail)."""
        return (
            '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>probe</title>'
            '</head><body><img alt="" src="http://example.com/x.png"></body></html>'
        )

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
