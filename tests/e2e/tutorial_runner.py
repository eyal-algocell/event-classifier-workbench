"""Run a walkthrough tutorial end to end (M11-T05, REQ-13.1-05, REQ-14.6-01).

``show_me`` presses "Show me" on every step: the app performs each action. ``let_me``
presses "Let me do it" and performs each step's action with real Playwright input
(mouse and keyboard), and answers each checkpoint with the text the page shows where the
tutorial's ``read`` says the answer is, never with a value from the API. Either way the
run must advance through every step, which the server allows only when the step's
``expect`` predicates pass, and end with the tutorial marked complete.
"""

from __future__ import annotations

import re
import time
from typing import Any

from playwright.sync_api import Locator, Page, expect
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from tests.e2e.conftest import Server

STEP_TIMEOUT = 90_000  # a step may wait on a bootstrap or a model fit


def _target(page: Page, tour_id: str) -> Locator:
    return page.locator(f'[data-tour-id="{tour_id}"]').first


def _field(loc: Locator, selector: str) -> Locator:
    tag = loc.evaluate("(el) => el.tagName.toLowerCase()")
    return loc if tag in selector.split(", ") else loc.locator(selector).first


def _go_home(page: Page) -> None:
    page.get_by_test_id("brand").click()
    expect(page.get_by_test_id("screen-home")).to_be_visible()


def perform(page: Page, step: dict[str, Any]) -> None:
    """The step's action as a user performs it: real clicks and key presses."""
    action = step["action"]
    if action is None:
        return
    kind = action["type"]
    if kind == "navigate":
        if action["screen"] == "home":
            _go_home(page)
        else:
            _target(page, f"step-{action['screen']}").click()
        return
    if kind == "load_dataset":
        _go_home(page)
        page.get_by_test_id("home-synthetic").click()
        page.get_by_test_id(f"synthetic-{action['dataset']}").click()
        expect(page.get_by_test_id("screen-load")).to_be_visible(timeout=STEP_TIMEOUT)
        return
    loc = _target(page, step["target"])
    if kind == "click":
        loc.click()
    elif kind == "set_value":
        field = _field(loc, "input, textarea")
        field.click()
        field.fill(action["value"])
        field.press("Tab")  # leave the field, as a user moving on would
    elif kind == "select":
        _field(loc, "select").select_option(action["value"])
    elif kind == "drag_threshold_to":
        # the threshold's drag surface, or the band's (where the nearer edge moves)
        surface = loc.locator("[data-testid=drag-surface], [data-testid=band-surface]").first
        box = surface.bounding_box()
        assert box is not None
        lo = float(surface.get_attribute("data-lo") or 0)
        hi = float(surface.get_attribute("data-hi") or 1)
        f = min(1.0, max(0.0, (action["value"] - lo) / ((hi - lo) or 1.0)))
        x, y = box["x"] + f * box["width"], box["y"] + box["height"] / 2
        page.mouse.move(x, y)  # press where the line should go, as a user does
        page.mouse.down()
        page.mouse.move(x + 1, y, steps=4)
        page.mouse.move(x, y, steps=4)
        page.mouse.up()
    elif kind == "press_keys":
        loc.focus()
        for key in action["keys"]:
            page.keyboard.press(key)
    else:
        raise NotImplementedError(f"the runner cannot perform {kind} yet")


def read_answer(page: Page, read: dict[str, Any]) -> str:
    """What a learner reads off the screen at ``read.selector``."""
    el = page.locator(read["selector"]).first
    expect(el).to_be_visible(timeout=STEP_TIMEOUT)
    text = el.inner_text().strip()
    if read.get("pattern"):
        m = re.search(read["pattern"], text)
        assert m is not None, f"{read['pattern']!r} not found in {text!r}"
        return m.group(1).strip()
    return text


def _count(page: Page) -> str:
    return page.get_by_test_id("tour-step-count").inner_text()


def _advanced(page: Page, i: int, n: int) -> bool:
    if i + 1 == n:
        return page.get_by_test_id("tour-finished").count() > 0
    loc = page.get_by_test_id("tour-step-count")
    return loc.count() > 0 and loc.inner_text() == f"Step {i + 2} of {n}"


def _wait_advance(page: Page, i: int, n: int, nudge: bool) -> None:
    """Wait for the server to accept the step. In let_me mode a step with nothing left to
    do (a reading step) is confirmed with "Check", as a learner would."""
    deadline = time.monotonic() + STEP_TIMEOUT / 1000
    last_nudge = time.monotonic()
    while not _advanced(page, i, n):
        assert time.monotonic() < deadline, f"step {i + 1} did not pass; at {_count(page)!r}"
        if nudge and time.monotonic() - last_nudge > 2:
            last_nudge = time.monotonic()
            try:  # the step may advance (and the button go) at any moment
                page.get_by_test_id("tour-check").click(timeout=500)
            except PlaywrightTimeout:
                pass
        page.wait_for_timeout(200)


def run_tutorial(page: Page, server: Server, tid: str, mode: str) -> None:
    tutorial = server.api.get(f"/api/tutorials/{tid}").json()
    steps = tutorial["steps"]
    n = len(steps)
    if page.get_by_test_id("screen-home").count() == 0:
        _go_home(page)
    page.get_by_test_id("home-walkthrough").click()
    page.get_by_test_id(f"tutorial-{tid}").click()
    for i, step in enumerate(steps):
        expect(page.get_by_test_id("tour-step-count")).to_have_text(
            f"Step {i + 1} of {n}", timeout=STEP_TIMEOUT
        )
        if mode == "show_me":
            page.get_by_test_id("tour-show-me").click()
            _wait_advance(page, i, n, nudge=False)
            continue
        cp = step["checkpoint"]
        if cp is None:
            let_me = page.get_by_test_id("tour-let-me")
            if let_me.count():  # the mode carries over from the previous step
                let_me.click()
            perform(page, step)
            _wait_advance(page, i, n, nudge=True)
            continue
        perform(page, step)
        assert cp.get("read"), f"{tid} step {i + 1}: a checkpoint needs `read` to be run"
        page.get_by_test_id("tour-answer-input").fill(read_answer(page, cp["read"]))
        page.get_by_test_id("tour-answer-submit").click()
        _wait_advance(page, i, n, nudge=False)
    expect(page.get_by_test_id("tour-finished")).to_be_visible()
    rows = {r["id"]: r for r in server.api.get("/api/tutorials").json()["tutorials"]}
    assert rows[tid]["completed"] is True
    page.get_by_test_id("tour-finished-close").click()
