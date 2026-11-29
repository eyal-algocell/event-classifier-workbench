"""M12-T06: zero outbound requests end to end (REQ-3-10, REQ-3-12, REQ-14.1-09, REQ-15-10).

The full D17 path and every shipped tutorial run against a server started with
``ECW_NETGUARD=1`` (every non-loopback connect, send or lookup in the server process is
refused and logged), while a Playwright listener records every request the browser
makes. Afterwards the guard's log is empty, every browser request went to 127.0.0.1,
and the PDF renderer blocked nothing. A deliberate outbound attempt shows the guard
catches and logs it, so an empty log means something.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page

from ecw.tutorials.loader import load_all
from tests.e2e.conftest import Server, start_server, stop_server
from tests.e2e.test_full_path import run_full_path
from tests.e2e.tutorial_runner import run_tutorial

pytestmark = [pytest.mark.e2e, pytest.mark.security]


@pytest.fixture()
def guarded(frontend_build: Path, tmp_path: Path) -> Iterator[Server]:
    s = start_server(tmp_path / "ecw_home", extra_env={"ECW_NETGUARD": "1"})
    try:
        yield s
    finally:
        stop_server(s)


@pytest.fixture()
def watched(browser: Browser, guarded: Server) -> Iterator[tuple[Page, list[str]]]:
    context = browser.new_context(viewport={"width": 1600, "height": 1000}, accept_downloads=True)
    page = context.new_page()
    page.set_default_timeout(30_000)
    hosts: list[str] = []
    page.on("request", lambda r: hosts.append(re.sub(r"^\w+://([^/:]+).*$", r"\1", r.url)))
    page.goto(guarded.url)
    page.wait_for_selector("[data-testid=shell]")
    yield page, hosts
    context.close()


def _clean(server: Server, hosts: list[str]) -> None:
    record = server.api.get("/api/_test/security").json()
    assert record == {"netguard": [], "pdf_blocked": []}
    log = server.home / "netguard.log"
    assert not log.exists() or log.read_text(encoding="utf-8") == ""
    others = sorted({h for h in hosts if h not in ("127.0.0.1",) and not h.startswith("data")})
    assert not others, others
    assert hosts  # the listener saw the app's own requests


def test_full_path_makes_no_outbound_request(
    watched: tuple[Page, list[str]], guarded: Server, tmp_path: Path
) -> None:
    page, hosts = watched
    run_full_path(page, guarded, tmp_path)
    _clean(guarded, hosts)


def test_every_tutorial_makes_no_outbound_request(
    watched: tuple[Page, list[str]], guarded: Server
) -> None:
    page, hosts = watched
    for tid in sorted(load_all(), key=lambda t: (len(t), t)):
        run_tutorial(page, guarded, tid, "show_me")
    _clean(guarded, hosts)


def test_the_guard_catches_a_deliberate_attempt(guarded: Server) -> None:
    """The check can fail: an attempt to reach another host is refused and logged."""
    r = guarded.api.post("/api/_test/outbound").json()
    assert r["blocked"] is True and r["error"] == "OutboundBlocked"
    record = guarded.api.get("/api/_test/security").json()["netguard"]
    assert any("203.0.113.7" in line for line in record)
    assert "203.0.113.7" in (guarded.home / "netguard.log").read_text(encoding="utf-8")
