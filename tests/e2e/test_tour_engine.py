"""M11-T04: the walkthrough overlay (REQ-13.1-01, REQ-13.1-03, REQ-13.1-04).

Driven on the four-step fixture tutorial (tests/fixtures/tutorials/fx.yaml, D02).
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Browser, Page, expect

from tests.e2e.axe import violations
from tests.e2e.conftest import Server, shot, start_server, stop_server


def _start(app: Page) -> None:
    app.get_by_test_id("home-walkthrough").click()
    app.get_by_test_id("tutorial-FX").click()
    expect(app.get_by_test_id("tour-card")).to_be_visible()


def _at(app: Page, n: int) -> None:
    expect(app.get_by_test_id("tour-step-count")).to_have_text(f"Step {n} of 4", timeout=20_000)


def _box(loc: Any) -> dict[str, float]:
    b: dict[str, float] | None = loc.bounding_box()
    assert b is not None
    return b


def _contains(outer: dict[str, float], inner: dict[str, float]) -> bool:
    return (
        outer["x"] <= inner["x"] + 0.5
        and outer["y"] <= inner["y"] + 0.5
        and outer["x"] + outer["width"] >= inner["x"] + inner["width"] - 0.5
        and outer["y"] + outer["height"] >= inner["y"] + inner["height"] - 0.5
    )


def _in_viewport(app: Page, b: dict[str, float]) -> bool:
    vp = app.viewport_size
    assert vp is not None
    return (
        b["x"] >= 0
        and b["y"] >= 0
        and b["x"] + b["width"] <= vp["width"]
        and (b["y"] + b["height"] <= vp["height"])
    )


def test_highlight_and_modes(app: Page, server: Server) -> None:
    _start(app)
    _at(app, 1)
    target = app.locator('[data-tour-id="step-profile"]')
    # the target is highlighted and everything else dimmed (four panels around it)
    assert _contains(_box(app.get_by_test_id("tour-highlight")), _box(target))
    assert app.locator(".tour-dim").count() == 4
    card = _box(app.get_by_test_id("tour-card"))
    t = _box(target)
    assert _in_viewport(app, card)
    # next to the target: just below or above it, or beside it
    gap = min(abs(card["y"] - (t["y"] + t["height"])), abs(t["y"] - (card["y"] + card["height"])),
              abs(card["x"] - (t["x"] + t["width"])))  # fmt: skip
    assert gap <= 20, (card, t)
    shot(app, "M11-T04", "overlay-step1")

    # Let me do it: the app does nothing and waits for the user
    app.get_by_test_id("tour-let-me").click()
    app.wait_for_timeout(1000)
    expect(app.get_by_test_id("screen-load")).to_be_visible()
    _at(app, 1)
    target.click()  # the user's own action, through the dimmed page
    _at(app, 2)

    # Show me: the app performs the step's action
    app.get_by_test_id("tour-show-me").click()
    expect(app.get_by_test_id("screen-single")).to_be_visible()
    _at(app, 3)
    assert _in_viewport(app, _box(app.get_by_test_id("tour-card")))
    shot(app, "M11-T04", "overlay-checkpoint")


def _to_checkpoint(app: Page) -> None:
    _start(app)
    app.get_by_test_id("tour-show-me").click()
    _at(app, 2)
    app.get_by_test_id("tour-show-me").click()
    _at(app, 3)


def test_wrong_answer_gets_hint(app: Page, server: Server) -> None:
    _to_checkpoint(app)
    field = app.get_by_test_id("tour-answer-input")
    field.fill("no such feature")
    app.get_by_test_id("tour-answer-submit").click()
    expect(app.get_by_test_id("tour-hint")).to_contain_text("read the first row")
    _at(app, 3)  # not advanced, and not blocked: another try is open
    expect(field).to_be_enabled()
    shot(app, "M11-T04", "overlay-hint")
    best = app.get_by_test_id("ranking-table").locator("tbody tr").first.locator("td").first
    field.fill(best.inner_text().strip())
    app.get_by_test_id("tour-answer-submit").click()
    _at(app, 4)
    app.get_by_test_id("tour-show-me").click()  # presses the arrow key on the threshold
    expect(app.get_by_test_id("tour-finished")).to_contain_text("works in both modes")
    app.get_by_test_id("tour-finished-close").click()
    expect(app.get_by_test_id("tour-finished")).to_have_count(0)


def test_esc_pauses_and_resume_returns_to_the_step(app: Page, server: Server) -> None:
    _start(app)
    app.get_by_test_id("tour-show-me").click()
    _at(app, 2)
    app.keyboard.press("Escape")
    expect(app.get_by_test_id("tour-card")).to_have_count(0)
    expect(app.get_by_test_id("screen-home")).to_be_visible()
    # the practice session is not one of the user's
    expect(app.get_by_test_id("home-recent")).to_have_count(0)
    app.get_by_test_id("home-resume").click()
    _at(app, 2)
    expect(app.get_by_test_id("screen-profile")).to_be_visible()  # where it stopped


def test_overlay_is_keyboard_operable_and_passes_axe(app: Page, server: Server) -> None:
    _start(app)
    _at(app, 1)
    # focus is on the card; Tab reaches its buttons and Enter uses them
    expect(app.locator("#tour-title")).to_be_focused()
    app.keyboard.press("Tab")
    expect(app.get_by_test_id("tour-show-me")).to_be_focused()
    app.keyboard.press("Enter")
    _at(app, 2)
    assert violations(app) == []
    app.get_by_test_id("tour-show-me").click()
    _at(app, 3)
    assert violations(app) == []


@pytest.fixture()
def fresh(frontend_build: Path, tmp_path: Path, browser: Browser) -> Iterator[tuple[Server, Page]]:
    """A server whose ECW_HOME has never been used: the first launch."""
    s = start_server(tmp_path / "ecw_home", first_launch=True)
    context = browser.new_context(viewport={"width": 1600, "height": 1000})
    page = context.new_page()
    page.set_default_timeout(15_000)
    try:
        page.goto(s.url)
        page.wait_for_selector("[data-testid=shell]")
        yield s, page
    finally:
        context.close()
        stop_server(s)


def test_first_launch_offers_the_walkthrough(fresh: tuple[Server, Page]) -> None:
    server, page = fresh
    expect(page.get_by_test_id("tour-offer")).to_be_visible()
    shot(page, "M11-T04", "first-launch-offer")
    page.get_by_test_id("tour-offer-dismiss").click()
    expect(page.get_by_test_id("tour-offer")).to_have_count(0)
    page.reload()
    page.wait_for_selector("[data-testid=shell]")
    page.wait_for_timeout(1000)
    expect(page.get_by_test_id("tour-offer")).to_have_count(0)  # asked once


def test_accepting_the_offer_starts_a_walkthrough(fresh: tuple[Server, Page]) -> None:
    server, page = fresh
    page.get_by_test_id("tour-offer-start").click()
    expect(page.get_by_test_id("tour-card")).to_be_visible()
    assert server.api.get("/api/tutorials").json()["first_launch"] is False


def test_the_walkthrough_runs_guided_and_gives_the_mode_back(app: Page, server: Server) -> None:
    """Tutorials are written for guided mode (its acknowledgements); the user's mode returns."""
    app.get_by_test_id("toggle-expert").check()
    _start(app)
    expect(app.get_by_test_id("toggle-expert")).not_to_be_checked()
    app.keyboard.press("Escape")
    expect(app.get_by_test_id("screen-home")).to_be_visible()
    expect(app.get_by_test_id("toggle-expert")).to_be_checked()


def test_opening_your_own_session_ends_the_walkthrough(app: Page, server: Server) -> None:
    mine = server.api.post("/api/dataset/synthetic", json={"id": "D07"}).json()["session_id"]
    app.reload()
    app.get_by_test_id("brand").click()
    _start(app)
    app.keyboard.press("Escape")
    expect(app.get_by_test_id("screen-home")).to_be_visible()
    app.get_by_test_id("home-resume").click()
    _at(app, 1)
    app.get_by_test_id("brand").click()  # Home, with the overlay still up
    app.get_by_test_id(f"recent-{mine}").click()
    expect(app.get_by_test_id("tour-card")).to_have_count(0)
    assert server.api.get("/api/session").json()["session_id"] == mine
    load = server.api.post("/api/dataset/synthetic", json={"id": "D02"}).json()["session_id"]
    assert not load.startswith("sbx-")  # nothing of the user's goes into the sandbox
