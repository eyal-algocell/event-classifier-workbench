"""M9-T23: keyboard operation and accessibility (REQ-10.4-06, REQ-14.1-06).

The Report screen arrives with M10-T09 and joins the axe matrix there.
"""

from __future__ import annotations

from typing import Any

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.axe import violations
from tests.e2e.conftest import Server, load_synthetic, set_theme, walk_to

SCREENS = ("home", "load", "profile", "single", "split", "combine")
READY = {
    "home": "home-load",
    "load": "mapping-table",
    "profile": "profile-table",
    "single": "metric-cards",
    "split": "split-checklist",
    "combine": "comparison",
}


def _analysis(app: Page, server: Server) -> None:
    load_synthetic(app, server, "D07")
    server.api.post(
        "/api/split", json={"mode": "stratified", "confirm": True, "revision": server.rev()}
    ).raise_for_status()
    server.api.post(
        "/api/model/fit",
        json={
            "family": "logistic",
            "features": ["f1", "f2"],
            "settings": {"C": 1.0},
            "revision": server.rev(),
        },
    ).raise_for_status()
    app.reload()


def _show(app: Page, screen: str) -> None:
    if screen == "home":
        app.get_by_test_id("brand").click()
    else:
        walk_to(app, screen)  # direct click in expert; Next through the steps in guided
    expect(app.get_by_test_id(READY[screen]).first).to_be_visible(timeout=60_000)
    app.wait_for_load_state("networkidle")  # later panels (stability, Refine) are in
    app.wait_for_timeout(300)  # let charts settle


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("mode", ["guided", "expert"])
def test_axe_zero_serious(app: Page, server: Server, theme: str, mode: str) -> None:
    """REQ-14.1-06: zero serious or critical axe violations, every screen, both themes
    and both modes."""
    _analysis(app, server)
    set_theme(app, theme)
    if mode == "expert":
        app.get_by_test_id("toggle-expert").check()
    else:
        walk_to(app, "combine")  # guided: reach every step the way a user does
    problems: dict[str, Any] = {}
    for screen in SCREENS:
        _show(app, screen)
        found = violations(app)
        if found:
            problems[screen] = found
    assert not problems, problems


FOCUSABLE = """() => [...document.querySelectorAll(
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]),' +
  'textarea:not([disabled]), summary, [tabindex]:not([tabindex="-1"])')]
  .filter((e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden'
      && !e.closest('[inert], [aria-hidden=true]'); })
  // a radio group is one Tab stop (arrows move inside it): its checked radio, else its first
  .filter((e, i, all) => e.type !== 'radio' || (e.name
    ? (e.checked || (![...all].some((o) => o.name === e.name && o.checked)
       && all.find((o) => o.name === e.name) === e))
    : true))"""

FOCUS_STYLE = """(e) => { const s = getComputedStyle(e);
  return [s.outlineStyle, s.outlineWidth, s.outlineColor, s.boxShadow].join('|'); }"""


def _key(el: Any) -> str:
    return str(el.evaluate("e => e.dataset.testid || e.id || e.outerHTML.slice(0, 80)"))


@pytest.mark.parametrize("screen", ["single", "combine"])
def test_keyboard_reachability_and_focus(app: Page, server: Server, screen: str) -> None:
    _analysis(app, server)
    app.get_by_test_id("toggle-expert").check()
    _show(app, screen)
    assert app.locator("[tabindex]:not([tabindex='-1']):not([tabindex='0'])").count() == 0
    expected = app.evaluate_handle(FOCUSABLE)
    order = [
        str(x)
        for x in app.evaluate(
            "els => els.map(e => e.dataset.testid || e.id || e.outerHTML.slice(0, 80))", expected
        )
    ]
    app.get_by_test_id("brand").focus()  # the first stop; Tab goes on from here
    seen: list[str] = [order[0]]
    no_ring: list[str] = []
    for _ in range(len(order) + 5):
        app.keyboard.press("Tab")
        el = app.evaluate_handle("() => document.activeElement")
        name = str(app.evaluate("e => e.dataset.testid || e.id || e.outerHTML.slice(0, 80)", el))
        if seen and name == seen[0]:
            break
        if name.startswith("<body"):
            continue
        focused = app.evaluate(FOCUS_STYLE, el)
        app.evaluate("e => e.blur()", el)
        plain = app.evaluate(FOCUS_STYLE, el)
        app.evaluate("e => e.focus({focusVisible: true})", el)
        if focused == plain:
            no_ring.append(name)
        seen.append(name)
    assert seen == order[: len(seen)] and len(seen) == len(order), (
        [x for x in order if x not in seen],
        [x for x in seen if x not in order],
    )
    assert not no_ring, no_ring


def test_tables_and_sliders_by_keyboard(app: Page, server: Server) -> None:
    _analysis(app, server)
    app.get_by_test_id("toggle-expert").check()
    _show(app, "single")
    rows = app.get_by_test_id("ranking-table").locator("tbody tr")
    rows.first.focus()
    app.keyboard.press("ArrowDown")
    expect(rows.nth(1)).to_be_focused()
    second = rows.nth(1).locator("td").first.inner_text().split(" — ")[0]
    app.keyboard.press("Enter")
    expect(app.locator("#single-title")).to_have_text(f"Single feature: {second}")
    app.keyboard.press("End")
    expect(rows.last).to_be_focused()
    app.keyboard.press("Home")
    expect(rows.first).to_be_focused()
    line = app.get_by_test_id("threshold-line")
    line.focus()
    values: list[str | None] = []
    for key in ("Home", "ArrowRight", "Shift+ArrowRight", "End", "ArrowLeft"):
        app.keyboard.press(key)
        app.wait_for_timeout(200)
        values.append(line.get_attribute("aria-valuenow"))
    lo, one, eleven, hi, back = (float(v or "nan") for v in values)
    assert lo < one < eleven <= hi and back < hi
    _show(app, "split")
    divider = app.locator("[data-testid^=divider-]").first
    divider.focus()
    before = divider.get_attribute("aria-valuenow")
    app.keyboard.press("ArrowLeft")
    expect(divider).not_to_have_attribute("aria-valuenow", before or "")


def test_stepper_by_keyboard(app: Page, server: Server) -> None:
    _analysis(app, server)
    app.get_by_test_id("step-profile").focus()
    app.keyboard.press("Enter")
    expect(app.get_by_test_id("step-profile")).to_have_attribute("aria-current", "step")
    nxt = app.get_by_test_id("btn-next")
    expect(nxt).to_be_enabled(timeout=30_000)  # waits for the screen's results
    nxt.focus()
    app.keyboard.press("Enter")
    expect(app.get_by_test_id("step-single")).to_have_attribute("aria-current", "step")


def test_no_keyboard_trap_in_drawer(app: Page, server: Server) -> None:
    _analysis(app, server)
    app.get_by_test_id("toggle-expert").check()  # expert: the drawer has its own controls
    _show(app, "single")
    app.get_by_test_id("card-tpr").get_by_test_id("info-tpr").click()
    drawer = app.get_by_test_id("drawer")
    expect(drawer.get_by_test_id("explanation")).to_be_visible()
    drawer.get_by_test_id("drawer-toggle").focus()
    left = False
    for _ in range(40):
        app.keyboard.press("Tab")
        inside = app.evaluate("() => !!document.activeElement.closest('[data-testid=drawer]')")
        if not inside:
            left = True
            break
    assert left, "Tab never leaves the drawer"
    app.keyboard.press("Shift+Tab")
    assert app.evaluate("() => !!document.activeElement.closest('[data-testid=drawer]')")
