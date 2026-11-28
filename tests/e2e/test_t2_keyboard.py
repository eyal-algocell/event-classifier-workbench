"""M11-T07, REQ-14.6-07: the whole of T2 can be done with the keyboard alone.

Focus moves with Tab (the runner only reads which element has focus); controls are used
with Enter, arrows and typing. A page-level listener records any pointer or mouse-down
event, and the test fails if one was dispatched.
"""

from __future__ import annotations

from typing import Any

from playwright.sync_api import Page, expect

from tests.e2e.conftest import Server
from tests.e2e.tutorial_runner import STEP_TIMEOUT, read_answer

LISTEN = """() => {
  window.__pointer = [];
  for (const t of ['pointerdown', 'mousedown', 'pointerup', 'mouseup']) {
    document.addEventListener(t, (e) => window.__pointer.push(t), true);
  }
}"""

MAX_TABS = 400


def tab_to(page: Page, selector: str) -> None:
    """Press Tab until the element matching ``selector`` (or one inside it) has focus."""
    for _ in range(MAX_TABS):
        hit = page.evaluate(
            "(sel) => { const a = document.activeElement; const t = document.querySelector(sel);"
            " return !!(a && t && (a === t || t.contains(a))); }",
            selector,
        )
        if hit:
            return
        page.keyboard.press("Tab")
    raise AssertionError(f"Tab never reached {selector}")


def _tour(tour_id: str) -> str:
    return f'[data-tour-id="{tour_id}"]'


def _focusable_in(tour_id: str, inner: str) -> str:
    return f"{_tour(tour_id)} {inner}, {_tour(tour_id)}:is({inner})"


def _wait(page: Page, i: int, n: int) -> None:
    if i + 1 == n:
        expect(page.get_by_test_id("tour-finished")).to_be_visible(timeout=STEP_TIMEOUT)
    else:
        expect(page.get_by_test_id("tour-step-count")).to_have_text(
            f"Step {i + 2} of {n}", timeout=STEP_TIMEOUT
        )


LINE = "[data-testid=threshold-line]"


def _now(page: Page) -> float:
    return float(
        page.evaluate("(s) => document.querySelector(s).getAttribute('aria-valuenow')", LINE)
    )


def _hold_arrows_to(page: Page, goal: float, near: float = 0.2) -> None:
    """Hold an arrow key (Shift for steps of ten while far away) until the threshold is
    within ``near`` of ``goal``; releasing the key commits it, once."""
    tab_to(page, LINE)
    key = "ArrowRight" if _now(page) < goal else "ArrowLeft"
    shift = False
    for _ in range(3000):
        now = _now(page)
        if abs(now - goal) <= near or (key == "ArrowRight") != (now < goal):
            break
        far = abs(now - goal) > 5 * near
        if far != shift:
            (page.keyboard.down if far else page.keyboard.up)("Shift")
            shift = far
        page.keyboard.down(key)  # a held key repeats keydown; one keyup at the end
        for _ in range(60):  # wait for the line to move before pressing again
            if _now(page) != now:
                break
            page.wait_for_timeout(50)
    if shift:
        page.keyboard.up("Shift")
    page.keyboard.up(key)
    assert abs(_now(page) - goal) <= 2 * near, f"the threshold stopped at {_now(page)}, not {goal}"


def _keyboard_action(page: Page, step: dict[str, Any]) -> None:
    action = step["action"]
    if action is None:
        return
    target = step["target"]
    kind = action["type"]
    if kind == "click":
        tab_to(page, _tour(target))
        # a checkbox or radio button is ticked with Space; buttons and links take Enter
        toggle = page.evaluate(
            "() => ['checkbox', 'radio'].includes(document.activeElement?.type ?? '')"
        )
        page.keyboard.press("Space" if toggle else "Enter")
    elif kind == "select":
        sel = _focusable_in(target, "select")
        tab_to(page, sel)
        for _ in range(20):  # arrow through the options, as a keyboard user does
            if page.evaluate("(s) => document.querySelector(s).value", sel) == action["value"]:
                break
            page.keyboard.press("ArrowDown")
        assert page.evaluate("(s) => document.querySelector(s).value", sel) == action["value"]
    elif kind == "set_value":
        tab_to(page, _focusable_in(target, "input"))
        page.keyboard.press("Control+a")
        page.keyboard.type(action["value"])
    elif kind == "drag_threshold_to":
        _hold_arrows_to(page, float(action["value"]))
    else:
        raise NotImplementedError(kind)


def test_t2_keyboard_only(app: Page, server: Server) -> None:
    app.evaluate(LISTEN)
    tutorial = server.api.get("/api/tutorials/T2").json()
    steps = tutorial["steps"]
    n = len(steps)
    tab_to(app, "[data-testid=home-walkthrough]")
    app.keyboard.press("Enter")
    tab_to(app, "[data-testid=tutorial-T2]")
    app.keyboard.press("Enter")
    for i, step in enumerate(steps):
        expect(app.get_by_test_id("tour-step-count")).to_have_text(
            f"Step {i + 1} of {n}", timeout=STEP_TIMEOUT
        )
        cp = step["checkpoint"]
        if cp is None:
            if app.get_by_test_id("tour-let-me").count():
                tab_to(app, "[data-testid=tour-let-me]")
                app.keyboard.press("Enter")
            _keyboard_action(app, step)
            if not step["expect"]:  # nothing for the app to see: confirm with Check
                tab_to(app, "[data-testid=tour-check]")
                app.keyboard.press("Enter")
        else:
            _keyboard_action(app, step)
            answer = read_answer(app, cp["read"])
            tab_to(app, "[data-testid=tour-answer-input]")
            app.keyboard.type(answer)
            app.keyboard.press("Enter")
        _wait(app, i, n)
    rows = {r["id"]: r for r in server.api.get("/api/tutorials").json()["tutorials"]}
    assert rows["T2"]["completed"] is True
    assert app.evaluate("() => window.__pointer") == []
