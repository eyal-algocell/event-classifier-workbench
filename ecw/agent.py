"""ECW from code: the HTTP API as a Python client and the ``ecw api`` command.

For agents and scripts that work in a terminal or a code environment instead of the web
app. The client calls the same routes as the web app, so sessions, undo and redo, the Test
lock, warnings and reports behave exactly as they do for a person; only the browser is
missing. By default it starts the ECW server inside its own process on a free 127.0.0.1
port; with ``url`` it attaches to an ``ecw serve`` that is already running. It only ever
talks to the loopback address (spec §3): nothing leaves the machine.

    from ecw.agent import Client

    with Client() as ecw:
        ecw.post("/api/dataset/synthetic", json={"id": "D17"})
        best = ecw.get("/api/ranking")["rows"][0]["feature"]
        ecw.post("/api/threshold", json={"feature": best, "criterion": "target_fpr",
                                          "params": {"alpha": 0.01}, "commit": True,
                                          "revision": "auto"})

A write that takes ``"revision"`` accepts ``"auto"``: the client fills in the session's
current revision. A request that starts a background task (HTTP 202 with ``task_id``,
e.g. a PDF report, a rule search, a refined bootstrap) is waited for, and its result is
returned. An error raises `EcwApiError` with the server's code, message and action.
"""

from __future__ import annotations

import json
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

LOOPBACK_HOSTS = ("127.0.0.1", "localhost")
TASK_END = ("done", "failed", "cancelled")
DEFAULT_TIMEOUT = 900.0  # seconds for one call, a waited task included (B = 2,000 at 100k rows)


class EcwApiError(Exception):
    """An error answer from ECW: HTTP status plus the server's code, message and action."""

    def __init__(self, status: int, envelope: Mapping[str, Any]) -> None:
        self.status = status
        self.envelope = dict(envelope)
        err = self.envelope.get("error", self.envelope)
        self.code = str(err.get("code", "error"))
        self.message = str(err.get("message", ""))
        self.action = str(err.get("action", ""))
        super().__init__(f"{status} {self.code}: {self.message} {self.action}".strip())


class Client:
    """One connection to ECW: an in-process server (default) or a running ``ecw serve``."""

    def __init__(self, url: str | None = None, *, timeout: float = DEFAULT_TIMEOUT) -> None:
        self.timeout = timeout
        self._server: Any = None
        self._thread: threading.Thread | None = None
        self._sock: socket.socket | None = None
        self.last_status = 0
        # no ProxyHandler from the environment or the registry: a proxy would carry the
        # data off the machine (spec §3)
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        if url is not None:
            parts = urllib.parse.urlsplit(url)
            if parts.scheme != "http" or parts.hostname not in LOOPBACK_HOSTS:
                raise ValueError(f"ECW runs on this computer only (http://127.0.0.1), not {url!r}")
            self.url = url.rstrip("/")
        else:
            self.url = self._start()

    # -- lifecycle -------------------------------------------------------------------

    def _start(self) -> str:
        import uvicorn

        from ecw.api.app import build_server_config
        from ecw.api.server import pick_socket

        self._sock = pick_socket(0, fall_through=False)
        port = self._sock.getsockname()[1]
        self._server = uvicorn.Server(build_server_config(port))
        self._thread = threading.Thread(
            target=self._server.run, kwargs={"sockets": [self._sock]}, name="ecw-agent-server",
            daemon=True,
        )  # fmt: skip
        self._thread.start()
        deadline = time.monotonic() + 60
        while not self._server.started:
            if not self._thread.is_alive() or time.monotonic() > deadline:
                self.close()
                raise RuntimeError("the ECW server did not start")
            time.sleep(0.02)
        from ecw.api.app import LOOPBACK

        return f"http://{LOOPBACK}:{port}"

    def close(self) -> None:
        if self._server is not None:
            self._server.should_exit = True
            if self._thread is not None:
                self._thread.join(timeout=30)
            self._server = None
        if self._sock is not None:
            self._sock.close()
            self._sock = None

    def __enter__(self) -> Client:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- requests --------------------------------------------------------------------

    def send(
        self,
        method: str,
        path: str,
        *,
        json_body: Any = None,
        query: Mapping[str, Any] | None = None,
        data: bytes | None = None,
        content_type: str | None = None,
    ) -> tuple[int, str, bytes]:
        """One raw request: (status, content type, body). Errors are returned, not raised."""
        url = self.url + path
        if query:
            url += "?" + urllib.parse.urlencode({k: v for k, v in query.items() if v is not None})
        headers = {"Accept": "application/json"}
        if json_body is not None:
            data = json.dumps(json_body).encode("utf-8")
            content_type = "application/json"
        if content_type:
            headers["Content-Type"] = content_type
        req = urllib.request.Request(  # noqa: S310 (self.url is loopback http only)
            url, data=data, method=method.upper(), headers=headers
        )
        try:
            with self._opener.open(req, timeout=self.timeout) as r:
                return r.status, r.headers.get("content-type", ""), r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get("content-type", ""), e.read()

    def request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,  # noqa: A002 (the familiar name for a JSON body)
        query: Mapping[str, Any] | None = None,
        data: bytes | None = None,
        content_type: str | None = None,
        wait: bool = True,
    ) -> Any:
        """Call ECW. Returns the parsed JSON answer (bytes for a file), the result of a
        background task once it has finished (``wait``), or raises `EcwApiError`."""
        if isinstance(json, dict) and json.get("revision") == "auto":
            json = {**json, "revision": self.revision()}
        status, ctype, body = self.send(
            method, path, json_body=json, query=query, data=data, content_type=content_type
        )
        self.last_status = status
        parsed: Any = _parse(ctype, body)
        if status >= 400:
            raise EcwApiError(status, parsed if isinstance(parsed, dict) else {"error": {}})
        if wait and status == 202 and isinstance(parsed, dict) and "task_id" in parsed:
            return self.wait(str(parsed["task_id"]))
        return parsed

    def get(self, path: str, **query: Any) -> Any:
        return self.request("GET", path, query=query or None)

    def post(self, path: str, json: Any = None, **kw: Any) -> Any:  # noqa: A002
        return self.request("POST", path, json=json, **kw)

    def put(self, path: str, json: Any = None, **kw: Any) -> Any:  # noqa: A002
        return self.request("PUT", path, json=json, **kw)

    def delete(self, path: str) -> Any:
        return self.request("DELETE", path)

    # -- helpers ---------------------------------------------------------------------

    def revision(self) -> int:
        """The active session's revision (what a write's ``revision`` must match)."""
        return int(self.get("/api/session")["revision"])

    def session_id(self) -> str | None:
        try:
            return str(self.get("/api/session")["session_id"])
        except EcwApiError:
            return None

    def wait(self, task_id: str, *, poll: float = 0.25) -> Any:
        """Wait for a background task; return its result or raise its error."""
        deadline = time.monotonic() + self.timeout
        while True:
            task = self.get(f"/api/tasks/{task_id}")
            if task["status"] == "done":
                return task.get("result")
            if task["status"] in TASK_END:
                raise EcwApiError(
                    409 if task["status"] == "cancelled" else 500,
                    {"error": {
                        "code": f"task_{task['status']}",
                        "message": task.get("error") or f"The task was {task['status']}.",
                        "action": task.get("action") or "Run it again.",
                    }},
                )  # fmt: skip
            if time.monotonic() > deadline:
                raise TimeoutError(f"task {task_id} did not finish in {self.timeout:.0f} s")
            time.sleep(poll)

    def upload(self, path: str | Path) -> Any:
        """Load a CSV/TSV/XLSX/XLS file from disk, as Load file does."""
        p = Path(path)
        return self.request(
            "POST", "/api/dataset", query={"name": p.name}, data=p.read_bytes(),
            content_type="application/octet-stream",
        )  # fmt: skip

    def download_report(self, fmt: str, out: str | Path, **options: Any) -> Path:
        """Export the report (``html``, ``json`` or ``pdf``) to ``out``. Options are the
        report body's: ``sections``, ``notes``, ``author``."""
        result = self.request("POST", "/api/report", json={"format": fmt, **options})
        data = result if isinstance(result, bytes) else None
        if isinstance(result, str):  # HTML, decoded as text
            data = result.encode("utf-8")
        elif isinstance(result, dict) and "file" in result:  # a PDF, written by a task
            data = self.request("GET", f"/api/report/file/{result['file']}")
        elif isinstance(result, dict):  # JSON report, already parsed
            data = json.dumps(result, indent=1).encode("utf-8")
        assert isinstance(data, bytes)
        target = Path(out)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return target


def _parse(ctype: str, body: bytes) -> Any:
    if "json" in ctype:
        try:
            return json.loads(body)
        except ValueError:
            return body
    if ctype.startswith("text/"):
        return body.decode("utf-8", errors="replace")
    return body


# -- `ecw api` ----------------------------------------------------------------------------

STATE_FILE = "agent.json"


def _selects_session(method: str, path: str) -> bool:
    """Calls that choose the active session themselves: the remembered one is not reopened
    first. (``/api/dataset/sheet`` acts on the active session, so it is reopened.)"""
    if method.upper() != "POST":
        return False
    return path in ("/api/dataset", "/api/dataset/synthetic") or (
        path.startswith("/api/sessions/") and path.endswith("/open")
    )


def _state_path() -> Path:
    from ecw.api.session import ecw_home

    return ecw_home() / STATE_FILE


def _remembered() -> str | None:
    try:
        return str(json.loads(_state_path().read_text(encoding="utf-8"))["session_id"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _remember(session_id: str) -> None:
    p = _state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"session_id": session_id}), encoding="utf-8", newline="\n")


@contextmanager
def _connected(url: str | None, reopen: bool, method: str, path: str) -> Iterator[Client]:
    """A client for one ``ecw api`` call. With its own server (no ``url``) each call is a
    new process, so the session the previous call used is reopened first and the active
    one remembered afterwards; a running ``ecw serve`` keeps its own state."""
    with Client(url) as c:
        own = url is None
        if own and reopen and not _selects_session(method, path) and (sid := _remembered()):
            try:
                c.post(f"/api/sessions/{sid}/open")
            except EcwApiError:
                pass  # deleted or unreadable: carry on without a session
        yield c
        if own and (sid := c.session_id()):
            _remember(sid)


def _fail(status: int, code: str, message: str, action: str) -> int:
    err = {"error": {"code": code, "message": message, "action": action}}
    print(json.dumps({"status": status, "body": err}, indent=1))
    return 1


def api_main(args: Any) -> int:
    """``ecw api METHOD PATH``: print ``{"status": ..., "body": ...}``; exit 1 on an error.
    An error found before ECW answers (bad arguments, no connection) has status 0."""
    try:
        body: Any = None
        if args.json_file:
            body = json.loads(Path(args.json_file).read_text(encoding="utf-8"))
        elif args.json:
            body = json.loads(args.json)
        query: dict[str, str] = {}
        for q in args.query or []:
            key, eq, value = q.partition("=")
            if not eq or not key:
                raise ValueError(f"--query needs KEY=VALUE, not {q!r}")
            query[key] = value
        upload = Path(args.upload).read_bytes() if args.upload else None
    except (ValueError, OSError) as e:
        return _fail(0, "bad_request", str(e), "Fix the command's arguments and run it again.")
    if args.no_wait and args.url is None:
        return _fail(
            0,
            "no_wait_needs_url",
            "--no-wait returns a task id, but without --url the server stops when this "
            "command ends, and the task with it.",
            "Start `ecw serve` and pass its address with --url, or drop --no-wait.",
        )
    out = Path(args.out) if args.out else None
    try:
        with _connected(args.url, not args.no_reopen, args.method, args.path) as c:
            return _call(c, args, body, query, upload, out)
    except (OSError, TimeoutError) as e:  # URLError is an OSError
        return _fail(0, "no_connection", f"ECW did not answer: {e}", "Check that ECW is running.")


def _call(
    c: Client, args: Any, body: Any, query: dict[str, str], upload: bytes | None, out: Path | None
) -> int:
    try:
        if upload is not None:
            query.setdefault("name", Path(args.upload).name)
            result = c.request(
                args.method, args.path, query=query, data=upload,
                content_type="application/octet-stream", wait=not args.no_wait,
            )  # fmt: skip
        else:
            result = c.request(
                args.method, args.path, json=body, query=query or None, wait=not args.no_wait
            )
        status = c.last_status
    except EcwApiError as e:
        print(json.dumps({"status": e.status, "body": e.envelope}, indent=1))
        return 1
    if out is not None:
        if isinstance(result, dict) and "file" in result and args.path == "/api/report":
            result = c.request("GET", f"/api/report/file/{result['file']}")
        data = (
            result if isinstance(result, bytes)
            else result.encode("utf-8") if isinstance(result, str)
            else json.dumps(result, indent=1).encode("utf-8")
        )  # fmt: skip
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        result = {"saved": str(out), "bytes": len(data)}
    elif isinstance(result, bytes):
        result = {"bytes": len(result), "note": "binary answer: pass --out FILE to save it"}
    print(json.dumps({"status": status, "body": result}, indent=1, default=str))
    return 0
