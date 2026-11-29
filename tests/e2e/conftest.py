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
from playwright.sync_api import Browser, Page, Playwright, expect, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeout

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "ecw" / "api" / "static"
SCREENSHOTS = Path(__file__).parent / "screenshots"
SYNTH = ROOT / "ecw" / "synth" / "data"
# fixture tutorials served next to the shipped ones (test mode only)
TUTORIAL_FIXTURES = ROOT / "tests" / "fixtures" / "tutorials"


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


def start_server(
    home: Path,
    *,
    first_launch: bool = False,
    python: str | None = None,
    cwd: Path = ROOT,
    extra_env: dict[str, str] | None = None,
) -> Server:
    """``first_launch=False`` answers the walkthrough offer beforehand, so it does not
    cover the screen in tests that are not about it. ``python`` runs another install of
    ECW (the clean-install test), from ``cwd``."""
    if not first_launch:
        home.mkdir(parents=True, exist_ok=True)
        (home / "prefs.json").write_text('{"first_launch_done": true}', encoding="utf-8")
    env = {
        **os.environ,
        "ECW_HOME": str(home),
        "ECW_TEST_MODE": "1",
        "ECW_TUTORIALS_EXTRA": str(TUTORIAL_FIXTURES),
        "PYTHONUNBUFFERED": "1",
        **(extra_env or {}),
    }
    proc = subprocess.Popen(
        [python or sys.executable, "-m", "ecw", "serve", "--no-browser", "--port", "0"],
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    assert proc.stdout is not None
    deadline = time.monotonic() + 60
    url = ""
    seen: list[str] = []
    while time.monotonic() < deadline and not url:
        line = proc.stdout.readline()
        if not line and proc.poll() is not None:
            break
        seen.append(line)
        m = re.search(r"http://127\.0\.0\.1:\d+", line)
        url = m.group(0) if m else ""
    if not url:
        # clean up here, or the leaked process and pipe fail the next test instead
        proc.kill()
        proc.wait()
        proc.stdout.close()
        raise AssertionError("ecw serve did not start:\n" + "".join(seen[-20:]))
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
    try:
        # a loaded machine can take well over 10 s to reap a killed server; giving up
        # early leaked the process and its pipe, whose ResourceWarnings failed later tests
        s.proc.wait(timeout=60)
    finally:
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
        if (sh) { sh.style.height = 'auto'; sh.style.minHeight = '100vh'; }
        if (cv) cv.style.overflow = 'visible';
    }""")
    # panels still loading below the fold grow the page during the capture, which then
    # cuts it off mid-table: wait until the height holds still for half a second
    page.evaluate("""async () => {
        let last = -1, same = 0;
        for (let i = 0; i < 200 && same < 10; i++) {
            const h = document.documentElement.scrollHeight;
            same = h === last ? same + 1 : 0; last = h;
            await new Promise((r) => setTimeout(r, 50));
        }
    }""")
    page.screenshot(path=str(out), full_page=True)
    page.evaluate("""() => {
        const sh = document.querySelector('.shell'); const cv = document.querySelector('.canvas');
        if (sh) { sh.style.height = ''; sh.style.minHeight = ''; } if (cv) cv.style.overflow = '';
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


STEP_ORDER = ("load", "profile", "single", "split", "combine", "report")


def acknowledge_all(page: Page) -> None:
    """Tick every unacknowledged warning in the drawer (guided mode)."""
    boxes = page.locator("[data-testid^=ack-warning-]:not(:checked)")
    while boxes.count():
        box = boxes.first
        key = box.get_attribute("data-testid")
        box.click()  # checked once the server has logged it
        expect(page.locator(f"[data-testid='{key}']:not(:checked)")).to_have_count(0)


def walk_to(page: Page, step: str) -> None:
    """Reach ``step`` the way a guided user does: Next through the steps in order,
    acknowledging warnings on the way (spec §2); in expert mode the rail is free."""
    target = page.get_by_test_id(f"step-{step}")
    enabled = [s for s in STEP_ORDER if page.get_by_test_id(f"step-{s}").is_enabled()]
    if (
        step not in enabled
        and page.locator("[data-testid=leftrail] [aria-current=step]").count() == 0
    ):
        page.get_by_test_id(f"step-{enabled[-1]}").click()
    for _ in STEP_ORDER:
        if target.is_enabled():
            target.click()
            expect(target).to_have_attribute("aria-current", "step")
            return
        nxt = page.get_by_test_id("btn-next")
        nxt.wait_for()
        requirement = page.get_by_test_id("next-requirement")
        if requirement.count():
            raise AssertionError(
                f"cannot pass this step in guided mode: {requirement.inner_text()}"
            )
        here = page.locator("[data-testid=leftrail] [aria-current=step]").get_attribute(
            "data-testid"
        )
        deadline = time.monotonic() + 60
        while (
            page.locator("[data-testid=leftrail] [aria-current=step]").get_attribute("data-testid")
            == here
        ):  # results and their warnings may still be arriving and moving the page
            assert time.monotonic() < deadline, f"Next never left {here}"
            acknowledge_all(page)
            if nxt.is_enabled():
                try:  # a warning arriving between the check and the click disables Next
                    nxt.click(timeout=2000)
                except PlaywrightTimeout:
                    pass  # the loop acknowledges it and tries again
            page.wait_for_timeout(100)
    raise AssertionError(f"could not reach step {step}")


def open_single(page: Page, server: Server, dataset_id: str = "D02") -> str:
    """Load a dataset and open Single feature; returns the selected (best) feature."""
    load_synthetic(page, server, dataset_id)
    walk_to(page, "single")
    page.get_by_test_id("threshold-line").wait_for(timeout=60_000)
    title = page.locator("#single-title").inner_text()
    return title.split(": ", 1)[1]


def api_threshold(server: Server, feature: str) -> dict[str, Any]:
    out: dict[str, Any] = server.api.get("/api/threshold", params={"feature": feature}).json()
    return out
