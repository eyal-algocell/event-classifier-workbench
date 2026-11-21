"""M8-T16: ``ecw serve`` (REQ-3-01)."""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx
import psutil
import pytest

from ecw import __version__, cli
from ecw.api import server

ROOT = Path(__file__).parents[2]


def test_serve_subprocess_binds_loopback_only(tmp_path: Path) -> None:
    env = {**os.environ, "ECW_HOME": str(tmp_path / "home"), "PYTHONUNBUFFERED": "1"}
    p = subprocess.Popen(
        [sys.executable, "-m", "ecw", "serve", "--no-browser", "--port", "0"],
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        assert p.stdout is not None
        line = ""
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            line = p.stdout.readline()
            if "http://127.0.0.1:" in line:
                break
        m = re.search(r"http://127\.0\.0\.1:(\d+)", line)
        assert m, line
        url, port = m.group(0), int(m.group(1))
        for _ in range(100):
            try:
                health = httpx.get(f"{url}/api/health", timeout=2)
                break
            except httpx.ConnectError:
                time.sleep(0.1)
        assert health.json() == {"status": "ok", "version": __version__}
        index = httpx.get(f"{url}/", timeout=2)
        assert index.status_code == 200 and "<html" in index.text.lower()
        # on Windows the venv python.exe is a launcher; the server may be its child
        proc = psutil.Process(p.pid)
        procs = [proc, *proc.children(recursive=True)]
        listening = [
            c
            for q in procs
            for c in q.net_connections(kind="inet")
            if c.status == psutil.CONN_LISTEN
        ]
        assert listening and all(c.laddr.ip == "127.0.0.1" for c in listening)
        assert {c.laddr.port for c in listening} == {port}
    finally:
        for q in psutil.Process(p.pid).children(recursive=True):
            q.kill()
        p.terminate()
        p.wait(timeout=10)
        if p.stdout is not None:
            p.stdout.close()


def test_browser_opened_once_without_no_browser(monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[str] = []
    monkeypatch.setattr(server.webbrowser, "open", lambda url, *a, **k: opened.append(url))
    ran: list[Any] = []
    monkeypatch.setattr(
        server, "_run", lambda sock, url, on_started: (ran.append(url), on_started())
    )
    assert cli.main(["serve", "--port", "0"]) == 0
    assert len(opened) == 1 and opened == ran
    assert opened[0].startswith("http://127.0.0.1:")


def test_no_browser_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[str] = []
    monkeypatch.setattr(server.webbrowser, "open", lambda url, *a, **k: opened.append(url))
    monkeypatch.setattr(server, "_run", lambda sock, url, on_started: on_started())
    assert cli.main(["serve", "--no-browser", "--port", "0"]) == 0
    assert opened == []


def test_busy_default_port_falls_through() -> None:
    busy = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    busy.bind(("127.0.0.1", 0))
    busy.listen()
    port = busy.getsockname()[1]
    try:
        s = server.pick_socket(port, fall_through=True)
        assert s.getsockname()[0] == "127.0.0.1" and s.getsockname()[1] != port
        s.close()
        with pytest.raises(OSError):
            server.pick_socket(port, fall_through=False)
    finally:
        busy.close()


def test_host_is_not_an_option(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        cli.main(["serve", "--host", "0.0.0.0", "--no-browser"])  # noqa: S104
    assert "--host" in capsys.readouterr().err
