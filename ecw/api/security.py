"""Security middleware (spec §3): loopback clients only, Host and Origin checks against
DNS rebinding and cross-site requests, a strict Content-Security-Policy, and no CORS.

Implemented as plain ASGI middleware so it wraps every response, including errors.
"""

from __future__ import annotations

import ipaddress
import json
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any
from urllib.parse import urlsplit

from ecw.api.errors import envelope

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

CSP = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "img-src 'self' data: blob:",
        "font-src 'self'",
        "connect-src 'self'",
        "worker-src 'self' blob:",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)
SECURITY_HEADERS = [
    (b"content-security-policy", CSP.encode()),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"cross-origin-resource-policy", b"same-origin"),
]
LOOPBACK_NAMES = {"127.0.0.1", "localhost", "::1"}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def is_loopback_ip(value: str) -> bool:
    try:
        return ipaddress.ip_address(value).is_loopback
    except ValueError:
        return False


def _hostname(host: str) -> str | None:
    """Host header → bare hostname, or None if malformed."""
    host = host.strip().lower()
    if host.startswith("["):
        end = host.find("]")
        if end < 0:
            return None
        rest = host[end + 1 :]
        if rest and not (rest.startswith(":") and rest[1:].isdigit()):
            return None
        return host[1:end]
    name, _, port = host.partition(":")
    if port and not port.isdigit():
        return None
    return name


def host_allowed(host: str) -> bool:
    name = _hostname(host)
    return name in LOOPBACK_NAMES


def origin_allowed(origin: str, host: str) -> bool:
    """Same origin only: scheme http and exactly the host:port this request was sent to,
    so another local web app (a dev server on another port) cannot change state."""
    if origin == "null":
        return False
    parts = urlsplit(origin)
    if parts.scheme != "http" or parts.path not in ("", "/") or parts.query:
        return False
    if (parts.hostname or "") not in LOOPBACK_NAMES:
        return False
    return parts.netloc.lower() == host.strip().lower()


class SecurityMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        client = scope.get("client") or ("", 0)
        problem: tuple[int, str, str, str] | None = None
        if not is_loopback_ip(str(client[0])):
            problem = (
                403,
                "not_loopback",
                "ECW only answers requests from this computer.",
                "Open ECW in a browser on the same computer, at http://127.0.0.1.",
            )
        elif not host_allowed(headers.get("host", "")):
            problem = (
                400,
                "bad_host",
                "This request was addressed to an unexpected host name.",
                "Open ECW at the http://127.0.0.1 address printed when it started.",
            )
        elif (
            scope.get("method", "GET") not in SAFE_METHODS
            and "origin" in headers
            and not (origin_allowed(headers["origin"], headers.get("host", "")))
        ):
            problem = (
                403,
                "bad_origin",
                "Changes can only come from the ECW page itself.",
                "Use ECW in its own browser tab at http://127.0.0.1.",
            )
        if problem is not None:
            await self._reject(send, *problem)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                kept = [
                    (k, v)
                    for k, v in message.get("headers", [])
                    if not k.lower().startswith(b"access-control-")
                ]
                message["headers"] = kept + SECURITY_HEADERS
            await send(message)

        await self.app(scope, receive, send_with_headers)

    @staticmethod
    async def _reject(send: Send, status: int, code: str, message: str, action: str) -> None:
        body = json.dumps(envelope(code, message, action)).encode()
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                    *SECURITY_HEADERS,
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
