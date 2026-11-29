"""``ecw serve`` (spec §3): pick a loopback port, start uvicorn on it, open the browser.

The listening socket is created here, bound to 127.0.0.1, and handed to uvicorn, so the
printed URL is the real one even with ``--port 0``. A busy default port falls through to
the next free one; an explicitly requested port does not.
"""

from __future__ import annotations

import os
import socket
import threading
import time
import webbrowser
from collections.abc import Callable

import uvicorn

from ecw.api.app import DEFAULT_PORT, LOOPBACK, build_server_config

FALL_THROUGH = 50


def pick_socket(port: int, *, fall_through: bool) -> socket.socket:
    last: OSError | None = None
    for candidate in range(port, port + (FALL_THROUGH if fall_through and port else 1)):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind((LOOPBACK, candidate))
            s.listen(128)
            return s
        except OSError as e:
            s.close()
            last = e
    raise last or OSError(f"no free port from {port}")


def _run(sock: socket.socket, url: str, on_started: Callable[[], None]) -> None:
    server = uvicorn.Server(build_server_config(sock.getsockname()[1]))

    def wait_started() -> None:
        while not server.started and not server.should_exit:
            time.sleep(0.05)
        if server.started:
            on_started()

    threading.Thread(target=wait_started, name="ecw-browser", daemon=True).start()
    server.run(sockets=[sock])


def serve_main(port: int = DEFAULT_PORT, *, open_browser: bool = True) -> int:
    if os.environ.get("ECW_NETGUARD") == "1":
        # every non-loopback connect, send or lookup in this process is refused and
        # logged to <ECW_HOME>/netguard.log (spec §3, §14.1; the security suite)
        from ecw import _netguard
        from ecw.api.session import ecw_home

        home = ecw_home()
        home.mkdir(parents=True, exist_ok=True)
        _netguard.install(log_path=home / "netguard.log")
    sock = pick_socket(port, fall_through=port == DEFAULT_PORT)
    url = f"http://{LOOPBACK}:{sock.getsockname()[1]}"
    print(f"ECW is running at {url}  (Ctrl+C to stop)", flush=True)

    def started() -> None:
        if open_browser:
            webbrowser.open(url)

    try:
        _run(sock, url, started)
    finally:
        sock.close()
    return 0
