"""M9-T22: empty, loading and error states (REQ-10.4-05, REQ-10.4-02, REQ-15-12 UI).

Six screens exist in M9; the Report screen and its states joined in M10-T09 (review M10).
Loading and error states come from the real server, slowed or failed by test-only flags.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.conftest import Server, load_synthetic, shot

FAILURE = "The server could not complete this request."
FAILURE_ACTION = "Retry; if it keeps failing, save your session."

# Click via the DOM and time until an inline progress indicator is in the document.
TIME_TO_PROGRESS = """async (sel) => {
  const t0 = performance.now();
  document.querySelector(sel).dispatchEvent(new MouseEvent('click', {bubbles: true}));
  return await new Promise((resolve) => {
    const check = () => document.querySelector('[data-testid=inline-progress]')
      ? resolve(performance.now() - t0) : requestAnimationFrame(check);
    check();
  });
}"""


@dataclass(frozen=True)
class Screen:
    name: str
    endpoint: str  # the request the screen waits on
    trigger: str  # CSS selector clicked to make the screen ask for it
    ready: str  # test id visible once the screen has its data
    prepare: Callable[[Page, Server], None]


def _session(app: Page, server: Server, split: bool = False) -> None:
    load_synthetic(app, server, "D02")
    if split:
        server.api.post(
            "/api/split", json={"mode": "stratified", "confirm": True, "revision": server.rev()}
        ).raise_for_status()
        app.reload()
    app.get_by_test_id("toggle-expert").check()  # free navigation: states, not the stepper


def _on(step: str, split: bool = False) -> Callable[[Page, Server], None]:
    def prepare(app: Page, server: Server) -> None:
        _session(app, server, split)
        app.get_by_test_id(f"step-{step}").click()

    return prepare


def _report(app: Page, server: Server) -> None:
    """A session with an operating point, on the Report screen, its first preview shown."""
    _session(app, server)
    rows = server.api.get("/api/ranking").json()["rows"]
    feature = next(r["feature"] for r in rows if not r.get("excluded"))
    server.api.post(
        "/api/threshold", json={"feature": feature, "commit": True, "revision": server.rev()}
    ).raise_for_status()
    app.get_by_test_id("step-report").click()
    expect(app.get_by_test_id("report-preview-image").first).to_be_visible(timeout=120_000)


SCREENS = [
    Screen("home", "/api/sessions", "[data-testid=brand]", "home-recent", _on("profile")),
    Screen("load", "/api/mapping", "[data-testid=role-f_d00]", "mapping-table", _on("load")),
    Screen("profile", "/api/profile", "[data-testid=step-profile]", "profile-table", _on("load")),
    Screen("single", "/api/ranking", "[data-testid=step-single]", "ranking-table", _on("profile")),
    Screen("split", "/api/split", "[data-testid=step-split]", "split-checklist", _on("single")),
    Screen(
        "combine", "/api/ranking", "[data-testid=step-combine]", "comparison", _on("split", True)
    ),
    Screen(
        "report", "/api/report", "[data-testid=report-preview]", "report-preview-image", _report
    ),
]
IDS = [s.name for s in SCREENS]


def _trigger(app: Page, sc: Screen) -> None:
    if sc.name == "load":
        app.locator(sc.trigger).select_option("ignore")  # a mapping change asks the server
    else:
        app.locator(sc.trigger).click()


@pytest.mark.parametrize("sc", SCREENS, ids=IDS)
def test_loading_is_inline(app: Page, server: Server, sc: Screen) -> None:
    """REQ-10.4-02: slow work shows inline progress within 150 ms, never a modal."""
    sc.prepare(app, server)
    server.flags(delay_ms=2500)
    if sc.name == "load":
        sel = app.locator(sc.trigger)
        sel.evaluate("e => { e.value = 'ignore'; }")
        took = app.evaluate(
            TIME_TO_PROGRESS.replace(
                "dispatchEvent(new MouseEvent('click', {bubbles: true}))",
                "dispatchEvent(new Event('change', {bubbles: true}))",
            ),
            sc.trigger,
        )
    else:
        took = app.evaluate(TIME_TO_PROGRESS, sc.trigger)
    assert took < 150, f"{sc.name}: progress after {took:.0f} ms"
    expect(app.get_by_test_id("inline-progress").first).to_be_visible()
    assert app.locator("[role=dialog], dialog[open]").count() == 0
    shot(app, "M9-T22", f"{sc.name}-loading")
    server.flags(delay_ms=0)
    expect(app.get_by_test_id(sc.ready).first).to_be_visible(timeout=60_000)


@pytest.mark.parametrize("sc", SCREENS, ids=IDS)
def test_error_shows_message_action_and_retry(app: Page, server: Server, sc: Screen) -> None:
    sc.prepare(app, server)
    server.flags(fail=[sc.endpoint])
    _trigger(app, sc)
    err = app.get_by_test_id("error-state").first
    expect(err).to_be_visible(timeout=30_000)
    expect(err).to_contain_text(FAILURE)
    expect(err).to_contain_text(FAILURE_ACTION)
    expect(app.get_by_test_id("leftrail")).to_be_visible()  # the shell stays usable
    shot(app, "M9-T22", f"{sc.name}-error")
    server.flags()
    err.get_by_test_id("error-retry").click()
    expect(app.get_by_test_id(sc.ready).first).to_be_visible(timeout=120_000)
    expect(app.get_by_test_id("error-state")).to_have_count(0)


EMPTY = [
    ("home", "home-load"),
    ("load", "choose-file"),
    ("profile", "empty-action"),
    ("single", "empty-action"),
    ("split", "empty-action"),
    ("combine", "empty-action"),
    ("report", "empty-action"),
]


@pytest.mark.parametrize(("screen", "action"), EMPTY, ids=[e[0] for e in EMPTY])
def test_every_screen_state(app: Page, server: Server, screen: str, action: str) -> None:
    """REQ-10.4-05: with nothing loaded, each screen says what to do next."""
    app.evaluate("s => sessionStorage.setItem('ecw.screen', s)", screen)
    app.reload()
    if screen in ("home", "load"):
        expect(app.get_by_test_id(f"screen-{screen}")).to_be_visible()
    else:
        expect(app.get_by_test_id(f"step-{screen}")).to_have_attribute("aria-current", "step")
        expect(app.get_by_test_id("empty-state")).to_contain_text("Load")
    button = app.get_by_test_id(action)
    expect(button).to_be_visible()
    expect(button).to_have_class("primary")
    shot(app, "M9-T22", f"{screen}-empty")
    if screen != "home":
        button.click()  # leads to loading data
        expect(
            app.locator("[data-testid=screen-load], [data-testid=home-file]").first
        ).to_be_attached()


def test_combine_empty_without_split(app: Page, server: Server) -> None:
    _session(app, server)
    app.get_by_test_id("step-combine").click()
    empty = app.get_by_test_id("combine-needs-split")
    expect(empty).to_be_visible()
    empty.get_by_test_id("goto-split").click()
    expect(app.get_by_test_id("screen-split")).to_be_visible()


def test_startup_failure_has_retry(app: Page, server: Server) -> None:
    _session(app, server)
    server.flags(fail=["/api/dataset"])
    app.reload()
    err = app.get_by_test_id("screen-starting").get_by_test_id("error-state")
    expect(err).to_contain_text(FAILURE)
    shot(app, "M9-T22", "startup-error")
    server.flags()
    err.get_by_test_id("error-retry").click()
    expect(app.get_by_test_id("screen-load")).to_be_visible(timeout=30_000)


@pytest.mark.parametrize(
    ("step", "endpoint"),
    [("profile", "/api/profile"), ("single", "/api/ranking")],
)
def test_render_error_is_caught_by_the_boundary(
    app: Page, server: Server, step: str, endpoint: str
) -> None:
    """REQ-15-12: an unexpected response never blanks the app; the shell stays usable."""
    _session(app, server)
    server.flags(corrupt=[endpoint])
    app.get_by_test_id(f"step-{step}").click()
    boundary = app.get_by_test_id("error-boundary")
    expect(boundary).to_be_visible(timeout=30_000)
    expect(boundary).to_contain_text("This view could not be shown.")
    for region in ("topbar", "leftrail", "drawer"):
        expect(app.get_by_test_id(region)).to_be_visible()
    shot(app, "M9-T22", f"boundary-{step}")
    server.flags()
    boundary.get_by_test_id("error-retry").click()
    expect(app.get_by_test_id(f"screen-{step}")).to_be_visible(timeout=60_000)
    expect(app.get_by_test_id("error-boundary")).to_have_count(0)
