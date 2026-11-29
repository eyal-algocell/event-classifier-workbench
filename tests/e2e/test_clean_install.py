"""M12-T07: a clean install works offline (REQ-3-01, REQ-15-09, REQ-15-10).

The wheel built from this checkout is installed into a fresh virtual environment with
its dependencies taken only from a local wheelhouse (``--no-index``). With the network
guard on, the installed ``ecw serve --no-browser`` starts, answers /api/health, serves
the app, and the walkthrough T1-T5 completes in Show-me mode against that install. The
wheel carries the built frontend, fonts, the metric catalog, the tutorials and the
shipped datasets, and none of node_modules, tests or source maps.

Run by ``nox -s clean_install``, which builds the frontend, the wheel and the wheelhouse
(ECW_WHEEL, ECW_WHEELHOUSE).
"""

from __future__ import annotations

import os
import subprocess
import sys
import venv
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page

from tests.e2e.conftest import Server, start_server, stop_server
from tests.e2e.tutorial_runner import run_tutorial

pytestmark = pytest.mark.clean_install

WHEEL = os.environ.get("ECW_WHEEL")
WHEELHOUSE = os.environ.get("ECW_WHEELHOUSE")
needs_build = pytest.mark.skipif(
    not (WHEEL and WHEELHOUSE), reason="run by `nox -s clean_install` (builds the wheel)"
)


@pytest.fixture(scope="module")
def installed(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The python of a fresh venv with only the wheel and its dependencies installed."""
    assert WHEEL and WHEELHOUSE
    env_dir = tmp_path_factory.mktemp("clean") / "venv"
    venv.create(env_dir, with_pip=True)
    py = env_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    subprocess.run(
        [str(py), "-m", "pip", "install", "--no-index", "--find-links", WHEELHOUSE, WHEEL],
        check=True,
        timeout=900,
    )
    return py


@needs_build
def test_wheel_contents() -> None:
    assert WHEEL
    names = zipfile.ZipFile(WHEEL).namelist()
    assert "ecw/api/static/index.html" in names
    assert any(n.startswith("ecw/api/static/assets/") and n.endswith(".js") for n in names)
    assert any(n.endswith(".woff2") for n in names)  # the bundled font
    assert "ecw/core/data/metrics.yaml" in names
    tutorials = [n for n in names if n.startswith("ecw/tutorials/") and n.endswith(".yaml")]
    assert len(tutorials) == 7
    assert any(n.startswith("ecw/synth/data/") and n.endswith(".csv") for n in names)
    bad = [n for n in names if "node_modules/" in n or n.startswith("tests/") or n.endswith(".map")]
    assert not bad, bad[:5]


@pytest.fixture()
def clean_server(installed: Path, tmp_path: Path) -> Iterator[Server]:
    # run from a folder outside the checkout, so nothing can import the source tree
    s = start_server(
        tmp_path / "home",
        python=str(installed),
        cwd=tmp_path,
        extra_env={"ECW_NETGUARD": "1", "ECW_TUTORIALS_EXTRA": ""},
    )
    try:
        yield s
    finally:
        stop_server(s)


@needs_build
def test_version_and_health(installed: Path, clean_server: Server, tmp_path: Path) -> None:
    # from a folder outside the checkout: `-m`/`-c` put the current folder on sys.path
    out = subprocess.run(
        [str(installed), "-m", "ecw", "--version"],
        capture_output=True,
        text=True,
        check=True,
        cwd=tmp_path,
    )
    origin = subprocess.run(
        [str(installed), "-c", "import ecw, pathlib; print(pathlib.Path(ecw.__file__).parent)"],
        capture_output=True,
        text=True,
        check=True,
        cwd=tmp_path,
    ).stdout.strip()
    assert "site-packages" in origin  # the installed copy, not this checkout
    assert out.stdout.startswith("ecw ")
    assert clean_server.api.get("/api/health").json()["status"] == "ok"
    page = clean_server.api.get("/")
    assert page.status_code == 200 and '<div id="root">' in page.text


@needs_build
@pytest.mark.parametrize("tid", ["T1", "T2", "T3", "T4", "T5"])
def test_core_walkthrough_on_the_install(browser: Browser, clean_server: Server, tid: str) -> None:
    context = browser.new_context(viewport={"width": 1600, "height": 1000})
    page: Page = context.new_page()
    page.set_default_timeout(30_000)
    try:
        page.goto(clean_server.url)
        page.wait_for_selector("[data-testid=shell]")
        run_tutorial(page, clean_server, tid, "show_me")
    finally:
        context.close()
    log = clean_server.home / "netguard.log"
    assert not log.exists() or not log.read_text(encoding="utf-8").strip(), "outbound attempt"
    assert sys.executable  # the test runner's own interpreter is unrelated to the install
