"""M9-T24: responsive chart grid (REQ-10.1-03)."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.conftest import Server, open_single, shot

COLUMNS = """() => [...document.querySelectorAll('[data-testid=screen-single] .chart-grid')]
  .map((g) => getComputedStyle(g).gridTemplateColumns.split(' ').filter(Boolean).length)"""


@pytest.mark.parametrize(("width", "columns"), [(1600, 3), (1599, 2), (1280, 2), (1279, 1)])
def test_columns_by_width(app: Page, server: Server, width: int, columns: int) -> None:
    app.set_viewport_size({"width": width, "height": 1000})
    open_single(app, server)
    expect(app.get_by_test_id("metric-cards")).to_be_visible(timeout=60_000)
    grids = app.evaluate(COLUMNS)
    assert grids and all(n == columns for n in grids), (width, grids)
    # no horizontal scrollbar on the page (the canvas scrolls only vertically)
    overflow = app.evaluate(
        """() => [document.documentElement, document.querySelector('.canvas')]
          .map((e) => e.scrollWidth - e.clientWidth)"""
    )
    assert all(o <= 0 for o in overflow), overflow
    plot = app.get_by_test_id("roc-plot")
    w = float(plot.get_attribute("data-plot-width") or "0")
    h = float(plot.get_attribute("data-plot-height") or "0")
    assert w > 100 and abs(w - h) <= 1, (w, h)
    # each chart sits in its own column: no panel is wider than its grid cell
    roc = app.get_by_test_id("roc-panel").bounding_box()
    grid = app.locator("[data-testid=screen-single] .chart-grid").first.bounding_box()
    assert roc and grid and roc["width"] <= grid["width"] / columns + 1
    shot(app, "M9-T24", f"single-{width}")
