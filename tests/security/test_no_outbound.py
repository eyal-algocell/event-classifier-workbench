"""M12-T06: zero outbound requests end to end (REQ-3-10, REQ-3-12, REQ-14.1-09, REQ-15-10).

The full D17 path and every shipped tutorial run against a server started with
``ECW_NETGUARD=1`` (every non-loopback connect, send or lookup in the server process is
refused and logged), while a Playwright listener records every request the browser
makes. Afterwards the guard's log is empty, every browser request went to 127.0.0.1,
and the PDF renderer blocked nothing. A deliberate outbound attempt shows the guard
catches and logs it, so an empty log means something.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlsplit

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
    urls: list[str] = []
    # the whole context: popups and workers too, not just this page
    context.on("request", lambda r: urls.append(r.url))
    page.goto(guarded.url)
    page.wait_for_selector("[data-testid=shell]")
    yield page, urls
    context.close()


LOCAL_SCHEMES = ("data", "blob")


def off_machine(urls: list[str]) -> list[str]:
    """Every request URL that is not inline data and not to the loopback server itself."""
    out = []
    for u in urls:
        parts = urlsplit(u)
        if parts.scheme in LOCAL_SCHEMES:
            continue
        if parts.hostname != "127.0.0.1":
            out.append(u)
    return sorted(set(out))


def _clean(server: Server, urls: list[str]) -> None:
    record = server.api.get("/api/_test/security").json()
    assert record == {"netguard": [], "pdf_blocked": []}
    log = server.home / "netguard.log"
    assert not log.exists() or log.read_text(encoding="utf-8") == ""
    others = off_machine(urls)
    assert not others, others[:10]
    assert urls  # the listener saw the app's own requests


def test_full_path_makes_no_outbound_request(
    watched: tuple[Page, list[str]], guarded: Server, tmp_path: Path
) -> None:
    page, urls = watched
    run_full_path(page, guarded, tmp_path)
    _clean(guarded, urls)


def test_every_tutorial_makes_no_outbound_request(
    watched: tuple[Page, list[str]], guarded: Server
) -> None:
    page, urls = watched
    for tid in sorted(load_all(), key=lambda t: (len(t), t)):
        run_tutorial(page, guarded, tid, "show_me")
    _clean(guarded, urls)


def test_the_guard_catches_a_deliberate_attempt(guarded: Server) -> None:
    """The check can fail: an attempt to reach another host is refused and logged."""
    r = guarded.api.post("/api/_test/outbound").json()
    assert r["blocked"] is True and r["error"] == "OutboundBlocked"
    record = guarded.api.get("/api/_test/security").json()["netguard"]
    assert any("203.0.113.7" in line for line in record)
    assert "203.0.113.7" in (guarded.home / "netguard.log").read_text(encoding="utf-8")


def test_off_machine_filter_can_fail() -> None:
    urls = [
        "http://127.0.0.1:8123/api/health",
        "data:image/png;base64,AAAA",
        "blob:http://127.0.0.1:8123/1234",
        "http://data.example.com/x",
        "https://datadoghq.com/intake",
        "http://localhost.evil.test/",
        "ws://10.0.0.5/socket",
    ]
    assert off_machine(urls) == sorted(urls[3:])
