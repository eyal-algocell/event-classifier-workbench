"""M9-T17: two-feature view (REQ-8.7-01..03 UI)."""

from __future__ import annotations

from playwright.sync_api import Page, expect

from tests.e2e.conftest import Server, load_synthetic, shot


def _open(
    app: Page, server: Server, ds: str, family: str = "logistic", settings: dict | None = None
) -> list[str]:  # type: ignore[type-arg]
    load_synthetic(app, server, ds)
    server.api.post(
        "/api/split", json={"mode": "stratified", "confirm": True, "revision": server.rev()}
    ).raise_for_status()
    feats = [
        r["feature"] for r in server.api.get("/api/ranking").json()["rows"] if not r["excluded"]
    ][:2]
    server.api.post(
        "/api/model/fit",
        json={
            "family": family,
            "features": feats,
            "settings": settings or {"C": 1.0},
            "revision": server.rev(),
        },
    ).raise_for_status()
    app.reload()
    app.get_by_test_id("step-combine").click()
    expect(app.get_by_test_id("tf-chart")).to_be_visible(timeout=60_000)
    return feats


def test_scatter_filled_and_hollow_with_line(app: Page, server: Server) -> None:
    _open(app, server, "D07")
    chart = app.get_by_test_id("tf-chart")
    dots = chart.get_by_test_id("scatter").locator("circle")
    assert dots.count() > 100
    hollow = chart.locator("circle.hollow").count()
    assert 0 < hollow < dots.count()
    assert chart.locator("circle.series-true").count() > 0
    assert chart.locator("circle.series-false").count() > 0
    expect(chart.get_by_test_id("boundary-line")).to_have_count(1)
    shot(app, "M9-T17", "two-feature-d07")


def test_tree_draws_step_regions(app: Page, server: Server) -> None:
    _open(app, server, "D09", family="tree", settings={"depth": 2})
    expect(app.get_by_test_id("tf-chart").get_by_test_id("boundary-rectangles")).to_have_count(1)


def test_d17_density_contours_no_points(app: Page, server: Server) -> None:
    _open(app, server, "D17")
    chart = app.get_by_test_id("tf-chart")
    expect(chart.get_by_test_id("contours-true")).to_have_count(1)
    expect(chart.get_by_test_id("contours-false")).to_have_count(1)
    expect(chart.get_by_test_id("scatter")).to_have_count(0)
    shot(app, "M9-T17", "two-feature-d17-density")


def test_expert_manual_line_joins_comparison(app: Page, server: Server) -> None:
    _open(app, server, "D07")
    app.get_by_test_id("toggle-expert").check()
    handle = app.get_by_test_id("manual-p2")
    expect(handle).to_be_visible()
    handle.focus()
    app.keyboard.press("ArrowUp")  # keyboard-operable; release commits the manual model
    expect(app.get_by_test_id("model-m2")).to_contain_text("manual", timeout=30_000)
    names = [r["name"] for r in server.api.get("/api/models").json()["comparison"]["rows"]]
    assert any(n.startswith("m2") for n in names)
    # adding m2 re-renders the view: wait for the new chart before reading positions
    expect(app.get_by_test_id("manual-p1")).to_be_visible(timeout=30_000)
    app.wait_for_load_state("networkidle")
    app.get_by_test_id("manual-p1").scroll_into_view_if_needed()
    box = app.get_by_test_id("manual-p1").bounding_box()
    assert box
    app.mouse.move(box["x"] + 7, box["y"] + 7)
    app.mouse.down()
    app.mouse.move(box["x"] + 60, box["y"] + 30, steps=4)
    app.mouse.up()
    expect(app.get_by_test_id("model-m3")).to_be_visible(timeout=30_000)
