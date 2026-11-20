"""Error envelope (spec §15): every non-2xx body is ``{error: {code, message, action}}``."""

from __future__ import annotations

from typing import Any


def envelope(code: str, message: str, action: str) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "action": action}}
