"""M9-T20: guided and expert modes (REQ-2-01, REQ-2-02, REQ-2-07, REQ-2-08, REQ-10.1-02,
REQ-10.2-08, REQ-10.3-05, REQ-14.6-04)."""

from __future__ import annotations

import json
import random
from typing import Any

from playwright.sync_api import Page, expect

from tests.e2e.conftest import Server, load_synthetic, open_single, shot, walk_to

STEPS = ("load", "profile", "single", "split", "combine", "report")
ANCHOR_JS = """() => {
  const c = document.querySelector('[data-testid=canvas]').getBoundingClientRect();
  const hit = document.elementFromPoint(c.left + 24, Math.max(c.top, 0) + 8);
  const el = hit && (hit.closest('.panel[data-testid]') || hit.closest('[data-testid]'));
  return el ? el.dataset.testid : null;
}"""


def _enabled(app: Page) -> dict[str, bool]:
    return {s: app.get_by_test_id(f"step-{s}").is_enabled() for s in STEPS}


def _config(server: Server) -> str:
    cfg: dict[str, Any] = server.api.get("/api/session").json()["config"]
    cfg.pop("ui_mode")
    return json.dumps(cfg, sort_keys=True)


def test_guided_stepper_is_linear(app: Page, server: Server) -> None:
    load_synthetic(app, server, "D02")
    expect(app.get_by_test_id("toggle-expert")).not_to_be_checked()  # guided by default
    assert _enabled(app) == {
        "load": True,
        "profile": True,
        "single": False,
        "split": False,
        "combine": False,
        "report": False,
    }
    app.get_by_test_id("step-profile").click()
    expect(app.get_by_test_id("btn-next")).to_have_text("Next: Single feature")
    walk_to(app, "single")
    assert _enabled(app)["single"] and not _enabled(app)["split"]
    app.get_by_test_id("threshold-line").wait_for(timeout=60_000)
    walk_to(app, "split")  # acknowledges the in-sample warning, then Next
    expect(app.get_by_test_id("step-split")).to_have_attribute("aria-current", "step")
    expect(app.get_by_test_id("next-requirement")).to_have_text("Confirm a split first.")
    expect(app.get_by_test_id("btn-next")).to_be_disabled()
    assert not _enabled(app)["combine"]
    shot(app, "M9-T20", "stepper-guided-split")
    app.get_by_test_id("toggle-expert").check()
    assert all(_enabled(app).values())  # expert: any step, any order
    expect(app.get_by_test_id("btn-next")).to_be_enabled()


def test_step_states(app: Page, server: Server) -> None:
    load_synthetic(app, server, "D02")
    expect(app.get_by_test_id("step-load")).to_have_attribute("data-state", "done")
    expect(app.get_by_test_id("step-profile")).to_have_attribute("data-state", "empty")
    walk_to(app, "split")  # acknowledges the in-sample warning on Single feature
    expect(app.get_by_test_id("step-profile")).to_have_attribute("data-state", "done")
    expect(app.get_by_test_id("step-single")).to_have_attribute("data-state", "warning")
    expect(app.get_by_test_id("step-split")).to_have_attribute("data-state", "empty")
    server.api.post(
        "/api/split", json={"mode": "stratified", "confirm": True, "revision": server.rev()}
    ).raise_for_status()
    app.reload()
    expect(app.get_by_test_id("step-split")).to_have_attribute("data-state", "done")
    expect(app.get_by_test_id("step-combine")).to_be_enabled()
    assert server.api.get("/api/session").json()["acknowledged"][0]["step"] == "single"


def test_warnings_block_in_guided(app: Page, server: Server) -> None:
    f = open_single(app, server, "D02")
    nxt = app.get_by_test_id("btn-next")
    expect(app.get_by_test_id("metric-cards").get_by_test_id("warning-in_sample")).to_be_visible(
        timeout=30_000
    )
    expect(nxt).to_be_disabled()
    expect(app.get_by_test_id("next-blocked")).to_be_visible()
    shot(app, "M9-T20", "warning-blocks-next")
    # expert: the same warning is a badge only
    app.get_by_test_id("toggle-expert").check()
    expect(nxt).to_be_enabled()
    expect(app.get_by_test_id("next-blocked")).to_have_count(0)
    app.get_by_test_id("toggle-expert").uncheck()
    expect(nxt).to_be_disabled()
    app.get_by_test_id("ack-warning-in_sample").click()
    expect(app.get_by_test_id("ack-warning-in_sample")).to_be_checked()
    expect(nxt).to_be_enabled()
    expect(app.get_by_test_id("drawer-warning-in_sample")).to_have_attribute(
        "data-acknowledged", "true"
    )
    acked = server.api.get("/api/session").json()["acknowledged"]
    assert [(a["key"], a["about"]) for a in acked] == [("in_sample", f"{f}, threshold")]


def test_density_by_mode(app: Page, server: Server) -> None:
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
    walk_to(app, "combine")
    table = app.get_by_test_id("comparison-table")
    expect(table).to_be_visible(timeout=60_000)
    shell = app.get_by_test_id("shell")
    expect(shell).to_have_class("shell mode-guided density-comfortable")
    guided_cols = table.locator("thead th").count()
    roc = app.get_by_test_id("comparison-roc").locator("svg")
    guided_w = roc.bounding_box()["width"]  # type: ignore[index]
    shot(app, "M9-T20", "density-guided")
    app.get_by_test_id("toggle-expert").check()
    expect(shell).to_have_class("shell mode-expert density-compact")
    expect(table.locator("thead th")).to_have_count(guided_cols + 1)  # paired p (DeLong)
    expect(table).to_contain_text("paired p")
    expert_w = roc.bounding_box()["width"]  # type: ignore[index]
    assert expert_w < guided_w
    cell = table.locator("tbody td").first
    assert float(cell.evaluate("e => parseFloat(getComputedStyle(e).fontSize)")) < 16
    shot(app, "M9-T20", "density-expert")


def test_mode_persists_across_reload(app: Page, server: Server) -> None:
    load_synthetic(app, server, "D02")
    before = server.api.get("/api/session").json()
    app.get_by_test_id("toggle-expert").check()
    for _ in range(50):  # the PUT is fire-and-forget; wait for it to land
        if server.api.get("/api/session").json()["mode"] == "expert":
            break
        app.wait_for_timeout(100)
    app.reload()
    expect(app.get_by_test_id("toggle-expert")).to_be_checked()
    after = server.api.get("/api/session").json()
    assert after["mode"] == "expert"
    assert after["can_undo"] == before["can_undo"] and after["revision"] == before["revision"]
    app.get_by_test_id("toggle-expert").uncheck()
    app.reload()
    expect(app.get_by_test_id("toggle-expert")).not_to_be_checked()


def test_expert_toggle_preserves_state(app: Page, server: Server) -> None:
    """REQ-14.6-04: ten seeded toggles mid-analysis on D17 change nothing but ui_mode."""
    f = open_single(app, server, "D17")
    line = app.get_by_test_id("threshold-line")
    line.focus()
    for _ in range(3):
        app.keyboard.press("Shift+ArrowRight")
    app.keyboard.up("Shift")
    expect(app.get_by_test_id("btn-undo")).to_be_enabled(timeout=15_000)
    app.get_by_test_id("metric-cards").scroll_into_view_if_needed()
    app.wait_for_timeout(300)
    config = _config(server)
    rule = app.get_by_test_id("status-rule").inner_text()
    anchor = app.evaluate(ANCHOR_JS)
    assert anchor, "nothing at the top of the canvas"
    rng = random.Random(20261123)
    toggle = app.get_by_test_id("toggle-expert")
    for i in range(10):
        app.wait_for_timeout(rng.randint(0, 400))
        toggle.click()
        expect(toggle).to_be_checked(checked=i % 2 == 0)
    app.wait_for_timeout(300)
    assert _config(server) == config
    assert app.locator("#single-title").inner_text() == f"Single feature: {f}"
    expect(app.get_by_test_id("status-rule")).to_have_text(rule)
    assert app.evaluate(ANCHOR_JS) == anchor
