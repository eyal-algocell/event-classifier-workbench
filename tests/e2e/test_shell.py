"""M9-T01: app shell, themes, fonts (REQ-10.1-01..05, REQ-10.3-01, -04, -06, REQ-3-05)."""

from __future__ import annotations

from playwright.sync_api import Page, expect

from tests.e2e.conftest import Server, load_synthetic, shot


def test_shell_regions_and_top_bar(app: Page, server: Server) -> None:
    load_synthetic(app, server, "D02")
    expect(app.get_by_test_id("topbar-dataset")).to_contain_text("D02")
    expect(app.get_by_test_id("topbar-dataset")).to_contain_text("rows")
    expect(app.get_by_test_id("topbar-split")).to_contain_text("not confirmed")
    expect(app.get_by_test_id("topbar-seed")).to_contain_text("20261120")
    for tid in ("toggle-expert", "btn-undo", "btn-redo", "btn-save", "btn-report"):
        expect(app.get_by_test_id(tid)).to_be_visible()
    steps = app.get_by_test_id("leftrail").locator("li")
    expect(steps).to_have_count(6)
    expect(steps).to_have_text(
        [
            "✓Load and map, done",  # synthetic data arrives mapped
            "2Profile, not done",
            "3Single feature, not done",
            "4Split, not done",
            "5Combine, not done",
            "6Report, not done",
        ]
    )
    expect(app.get_by_test_id("canvas")).to_be_visible()
    expect(app.get_by_test_id("drawer")).to_be_visible()
    expect(app.get_by_test_id("status-strip")).to_have_count(0)  # no threshold yet
    shot(app, "M9-T01", "shell-light")


def test_theme_toggle_persists_across_reload(app: Page) -> None:
    html = app.locator("html")
    expect(html).to_have_attribute("data-theme", "light")
    app.get_by_test_id("toggle-theme").click()
    expect(html).to_have_attribute("data-theme", "dark")
    app.reload()
    app.wait_for_selector("[data-testid=shell]")
    expect(html).to_have_attribute("data-theme", "dark")
    shot(app, "M9-T01", "shell-dark-empty")
    bg = app.evaluate("getComputedStyle(document.body).backgroundColor")
    assert bg == "rgb(18, 21, 27)"


def test_fonts_load_from_assets_only(app: Page, server: Server, origins: list[str]) -> None:
    app.reload()
    app.wait_for_selector("[data-testid=shell]")
    app.wait_for_load_state("networkidle")
    family = app.evaluate("getComputedStyle(document.body).fontFamily")
    assert family.startswith('"Inter Variable"')
    loaded = app.evaluate(
        "document.fonts.ready.then(() => [...document.fonts].filter(f => f.status === 'loaded')"
        ".map(f => f.family))"
    )
    assert any("Inter Variable" in f for f in loaded)
    assert origins and set(origins) == {server.url}
    fonts = [
        u
        for u in app.evaluate("performance.getEntriesByType('resource').map(e => e.name)")
        if u.endswith(".woff2")
    ]
    assert fonts and all(u.startswith(f"{server.url}/assets/") for u in fonts)
