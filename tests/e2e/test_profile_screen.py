"""M9-T07: profile screen (REQ-10.2-03, REQ-4-13..16 UI)."""

from __future__ import annotations

from playwright.sync_api import Page, expect

from ecw.core.format import format_count, format_rate
from tests.e2e.conftest import Server, load_synthetic, set_theme, shot


def _open(app: Page, server: Server, dataset: str = "D02") -> None:
    load_synthetic(app, server, dataset)
    app.get_by_test_id("step-profile").click()
    expect(app.get_by_test_id("screen-profile")).to_be_visible()


def test_summary_equals_api(app: Page, server: Server) -> None:
    _open(app, server)
    s = server.api.get("/api/profile").json()["summary"]
    expect(app.get_by_test_id("sum-rows")).to_have_text(format_count(s["rows"]))
    expect(app.get_by_test_id("sum-features")).to_have_text(format_count(s["features"]))
    expect(app.get_by_test_id("sum-ratio")).to_have_text(s["ratio"])
    prevalence = format_rate(s["prevalence"], "guided")
    expect(app.get_by_test_id("sum-prevalence")).to_have_text(prevalence)
    expect(app.get_by_test_id("data-part")).to_have_text("all data, descriptive only")
    shot(app, "M9-T07", "profile-d02-light")


def test_table_sorts_by_auc_and_resorts(app: Page, server: Server) -> None:
    _open(app, server, "D02")
    rows = server.api.get("/api/profile").json()["features"]
    by_auc = [r["feature"] for r in sorted(rows, key=lambda r: (r["excluded"], -(r["auc"] or -1)))]
    table = app.get_by_test_id("profile-table")
    first_cells = table.locator("tbody tr td:first-child")
    expect(first_cells).to_have_text(by_auc)
    table.get_by_test_id("sort-feature").click()
    by_name_desc = sorted((r["feature"] for r in rows), reverse=True)
    expect(first_cells).to_have_text(by_name_desc)
    table.get_by_test_id("sort-feature").press("Enter")
    expect(first_cells).to_have_text(sorted(r["feature"] for r in rows))


def test_selecting_a_row_shows_distribution(app: Page, server: Server) -> None:
    _open(app, server)
    table = app.get_by_test_id("profile-table")
    second = table.locator("tbody tr").nth(1)
    name = second.locator("td").first.inner_text()
    second.click()
    dist = app.get_by_test_id("profile-distribution")
    expect(dist.locator("h2")).to_have_text(name)
    expect(dist.get_by_test_id("bars-true")).to_be_visible()
    expect(dist.get_by_test_id("bars-false")).to_be_visible()
    api = server.api.get(f"/api/profile/feature/{name}").json()
    assert dist.get_by_test_id("bars-true").locator("rect").count() == len(api["pos_counts"])
    assert dist.get_by_test_id("bars-false").locator("rect").count() == len(api["neg_counts"])
    expect(dist.get_by_test_id("box-true")).to_be_visible()
    expect(dist.get_by_test_id("box-false")).to_be_visible()
    dist.get_by_test_id("toggle-kde").check()
    expect(dist.get_by_test_id("kde-true")).to_be_visible()
    # keyboard: arrow down then Enter selects the next row
    table.locator("tbody tr").nth(1).focus()
    app.keyboard.press("ArrowDown")
    app.keyboard.press("Enter")
    third = table.locator("tbody tr").nth(2).locator("td").first.inner_text()
    expect(dist.locator("h2")).to_have_text(third)


def test_heatmap_in_clustered_order(app: Page, server: Server) -> None:
    _open(app, server, "D13")
    corr = server.api.get("/api/profile/correlation").json()
    heat = app.get_by_test_id("profile-heatmap")
    expect(heat.get_by_test_id("heatmap-label")).to_have_text(corr["order"])
    cell = heat.locator("rect[data-row]").first
    expect(cell.locator("title")).to_have_count(1)
    set_theme(app, "dark")
    app.get_by_test_id("step-profile").click()
    shot(app, "M9-T07", "profile-d13-dark")


def test_pick_feature_opens_single_feature(app: Page, server: Server) -> None:
    _open(app, server)
    app.get_by_test_id("pick-feature").click()
    expect(app.get_by_test_id("screen-single")).to_be_visible()
