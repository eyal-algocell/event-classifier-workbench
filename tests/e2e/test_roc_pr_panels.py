"""M9-T10: ROC and PR panels (REQ-5.4-02, REQ-5.4-03, REQ-10.3-02, REQ-5.2-05 promotion)."""

from __future__ import annotations

from playwright.sync_api import Page, expect

from tests.e2e.conftest import Server, api_threshold, open_single, shot


def test_roc_is_square(app: Page, server: Server) -> None:
    open_single(app, server)
    plot = app.get_by_test_id("roc-plot")
    w = float(plot.get_attribute("data-plot-width") or "0")
    h = float(plot.get_attribute("data-plot-height") or "0")
    assert w > 100 and abs(w - h) <= 1
    chance = app.get_by_test_id("roc-panel").get_by_test_id("chance-line").bounding_box()
    assert chance and abs(chance["width"] - chance["height"]) <= 1
    ticks = (
        app.get_by_test_id("roc-panel")
        .locator(".axis text")
        .evaluate_all("els => els.map(e => e.textContent)")
    )
    assert "0.0" in ticks and "1.0" in ticks


def test_roc_panel_contents(app: Page, server: Server) -> None:
    f = open_single(app, server)
    roc = app.get_by_test_id("roc-panel")
    chance = roc.get_by_test_id("chance-line")
    dash = chance.evaluate("e => getComputedStyle(e).strokeDasharray")
    assert dash not in ("", "none")
    expect(roc.get_by_test_id("op-point")).to_be_visible()
    expect(roc.get_by_test_id("crosshair")).to_have_count(1)
    expect(roc.get_by_test_id("roc-band")).to_be_visible(timeout=60_000)
    t = api_threshold(server, f)
    c = t["confusion"]["counts"]
    op = roc.get_by_test_id("op-point")
    assert abs(float(op.get_attribute("data-x") or "0") - c["fp"] / (c["fp"] + c["tn"])) < 1e-12
    assert abs(float(op.get_attribute("data-y") or "0") - c["tp"] / (c["tp"] + c["fn"])) < 1e-12
    # a manual move shows the criterion optimum with a different marker
    expect(roc.get_by_test_id("optimal-point")).to_have_count(0)
    app.get_by_test_id("threshold-line").focus()
    app.keyboard.press("Shift+ArrowRight")
    opt = roc.get_by_test_id("optimal-point")
    expect(opt).to_be_visible(timeout=15_000)
    assert opt.get_attribute("class") != op.get_attribute("class")
    shot(app, "M9-T10", "roc-manual-and-optimal")


def test_pr_point(app: Page, server: Server) -> None:
    open_single(app, server)
    roc_op = app.get_by_test_id("roc-panel").get_by_test_id("op-point")
    pr_op = app.get_by_test_id("pr-panel").get_by_test_id("op-point")
    expect(pr_op).to_be_visible()
    # recall on the PR panel is the ROC point's TPR
    assert pr_op.get_attribute("data-x") == roc_op.get_attribute("data-y")


def test_pr_leads_when_events_are_rare(app: Page, server: Server) -> None:
    open_single(app, server, "D05")
    grid = app.get_by_test_id("single-grid")
    expect(app.get_by_test_id("pr-panel")).to_have_attribute("data-main", "true")
    expect(app.get_by_test_id("roc-panel")).to_have_attribute("data-main", "false")
    order = grid.locator("> div").evaluate_all("els => els.map(e => e.dataset.testid)")
    assert order.index("pr-panel") < order.index("roc-panel")
    expect(app.get_by_test_id("imbalance-note")).to_be_visible()
    shot(app, "M9-T10", "pr-promoted-d05")


def test_roc_leads_when_balanced(app: Page, server: Server) -> None:
    open_single(app, server, "D02")
    expect(app.get_by_test_id("roc-panel")).to_have_attribute("data-main", "true")
    expect(app.get_by_test_id("imbalance-note")).to_have_count(0)
