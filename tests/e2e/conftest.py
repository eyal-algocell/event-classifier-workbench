"""End-to-end fixtures (M9): the built frontend served by a real ``ecw serve`` subprocess
on a temporary ECW_HOME, driven by Playwright. The engine is never mocked; the test-only
flags (ECW_TEST_MODE=1) can only delay or fail responses."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import psutil
import pytest
from playwright.sync_api import Browser, Page, Playwright, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "ecw" / "api" / "static"
SCREENSHOTS = Path(__file__).parent / "screenshots"
SYNTH = ROOT / "ecw" / "synth" / "data"


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if Path(str(item.fspath)).is_relative_to(Path(__file__).parent):
            item.add_marker(pytest.mark.e2e)


def _newest(path: Path) -> float:
    return max((p.stat().st_mtime for p in path.rglob("*") if p.is_file()), default=0.0)


@pytest.fixture(scope="session")
def frontend_build() -> Path:
    index = STATIC / "index.html"
    src = ROOT / "frontend" / "src"
    if not index.is_file() or index.stat().st_mtime < _newest(src):
        npm = "npm.cmd" if os.name == "nt" else "npm"
        subprocess.run(
            [npm, "--prefix", str(ROOT / "frontend"), "run", "build"],
            check=True,
            cwd=ROOT,
            timeout=600,
        )
    return STATIC


@dataclass
class Server:
    url: str
    home: Path
    proc: subprocess.Popen[str]
    api: httpx.Client = field(init=False)

    def __post_init__(self) -> None:
        self.api = httpx.Client(base_url=self.url, timeout=120)

    def flags(self, **flags: Any) -> None:
        self.api.post("/api/_test/flags", json=flags).raise_for_status()

    def rev(self) -> int:
        return int(self.api.get("/api/session").json()["revision"])


def start_server(home: Path) -> Server:
    env = {**os.environ, "ECW_HOME": str(home), "ECW_TEST_MODE": "1", "PYTHONUNBUFFERED": "1"}
    proc = subprocess.Popen(
        [sys.executable, "-m", "ecw", "serve", "--no-browser", "--port", "0"],
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    assert proc.stdout is not None
    deadline = time.monotonic() + 60
    url = ""
    while time.monotonic() < deadline and not url:
        m = re.search(r"http://127\.0\.0\.1:\d+", proc.stdout.readline())
        url = m.group(0) if m else ""
    assert url, "ecw serve did not start"
    s = Server(url, home, proc)
    for _ in range(200):
        try:
            if s.api.get("/api/health").status_code == 200:
                return s
        except httpx.TransportError:
            time.sleep(0.05)
    raise AssertionError("ecw serve is not answering")


def stop_server(s: Server) -> None:
    s.api.close()
    try:
        for child in psutil.Process(s.proc.pid).children(recursive=True):
            child.kill()
    except psutil.NoSuchProcess:
        pass
    s.proc.kill()
    s.proc.wait(timeout=10)
    if s.proc.stdout is not None:
        s.proc.stdout.close()


@pytest.fixture()
def server(frontend_build: Path, tmp_path: Path) -> Iterator[Server]:
    s = start_server(tmp_path / "ecw_home")
    try:
        yield s
    finally:
        stop_server(s)


@pytest.fixture(scope="session")
def playwright_instance() -> Iterator[Playwright]:
    with sync_playwright() as p:
        yield p


@pytest.fixture(scope="session")
def browser(playwright_instance: Playwright) -> Iterator[Browser]:
    b = playwright_instance.chromium.launch()
    yield b
    b.close()


@pytest.fixture()
def page(browser: Browser) -> Iterator[Page]:
    context = browser.new_context(viewport={"width": 1600, "height": 1000}, accept_downloads=True)
    p = context.new_page()
    yield p
    context.close()


@pytest.fixture()
def origins(page: Page) -> list[str]:
    """Origin of every request the page makes (no request may leave 127.0.0.1)."""
    seen: list[str] = []
    page.on("request", lambda r: seen.append(re.sub(r"^(\w+://[^/]+).*$", r"\1", r.url)))
    return seen


@pytest.fixture()
def app(page: Page, server: Server, origins: list[str]) -> Page:
    page.set_default_timeout(15_000)
    page.goto(server.url)
    page.wait_for_selector("[data-testid=shell]")
    return page


def shot(page: Page, task: str, name: str) -> Path:
    """Full-content screenshot: the canvas normally scrolls inside a fixed-height shell, so
    unclip it for the capture (via the CSSOM: the CSP forbids injected style tags)."""
    out = SCREENSHOTS / task / f"{name}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    page.evaluate("""() => {
        const sh = document.querySelector('.shell'); const cv = document.querySelector('.canvas');
        if (sh) sh.style.height = 'auto'; if (cv) cv.style.overflow = 'visible';
    }""")
    page.screenshot(path=str(out), full_page=True)
    page.evaluate("""() => {
        const sh = document.querySelector('.shell'); const cv = document.querySelector('.canvas');
        if (sh) sh.style.height = ''; if (cv) cv.style.overflow = '';
    }""")
    return out


def set_theme(page: Page, theme: str) -> None:
    page.evaluate("t => { localStorage.setItem('ecw.theme', t); }", theme)
    page.reload()
    page.wait_for_selector("[data-testid=shell]")


def load_synthetic(page: Page, server: Server, dataset_id: str = "D02") -> None:
    """Load a shipped dataset through the UI's own API and open it in the page."""
    server.api.post("/api/dataset/synthetic", json={"id": dataset_id}).raise_for_status()
    page.reload()
    page.wait_for_selector("[data-testid=shell]")


def open_single(page: Page, server: Server, dataset_id: str = "D02") -> str:
    """Load a dataset and open Single feature; returns the selected (best) feature."""
    load_synthetic(page, server, dataset_id)
    page.get_by_test_id("step-single").click()
    page.get_by_test_id("threshold-line").wait_for(timeout=60_000)
    title = page.locator("#single-title").inner_text()
    return title.split(": ", 1)[1]


def api_threshold(server: Server, feature: str) -> dict[str, Any]:
    out: dict[str, Any] = server.api.get("/api/threshold", params={"feature": feature}).json()
    return out
