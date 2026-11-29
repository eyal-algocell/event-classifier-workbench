"""M12-T06: the Content-Security-Policy blocks off-machine assets in a real browser
(REQ-3-10, REQ-14.1-09).

A test-mode page served with the app's own headers tries to load an image from
example.com. The browser must refuse it under the CSP and report the violation: this is
the proof that the "no outbound request" checks can fail.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page

from tests.e2e.conftest import Server, start_server, stop_server

pytestmark = [pytest.mark.e2e, pytest.mark.security]


@pytest.fixture()
def probe_server(frontend_build: Path, tmp_path: Path) -> Iterator[Server]:
    s = start_server(tmp_path / "ecw_home")
    try:
        yield s
    finally:
        stop_server(s)


def test_injected_image_is_blocked_and_reported(browser: Browser, probe_server: Server) -> None:
    context = browser.new_context()
    page: Page = context.new_page()
    console: list[str] = []
    reached: list[str] = []
    page.on("console", lambda m: console.append(m.text))
    page.on("requestfinished", lambda r: reached.append(r.url))
    try:
        page.add_init_script(
            "window.__csp = [];"
            "document.addEventListener('securitypolicyviolation',"
            " (e) => window.__csp.push(e.blockedURI + ' ' + e.violatedDirective));"
        )
        page.goto(probe_server.url + "/api/_test/csp-probe")
        page.wait_for_load_state("load")
        page.wait_for_timeout(500)
        violations = page.evaluate("() => window.__csp")
        loaded = page.evaluate("() => document.images[0].naturalWidth")
    finally:
        context.close()
    assert any("example.com" in v and "img-src" in v for v in violations), violations
    assert any("Content Security Policy" in c or "Content-Security-Policy" in c for c in console)
    assert loaded == 0
    assert not [u for u in reached if "example.com" in u]
