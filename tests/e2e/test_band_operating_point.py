"""A committed band is the feature's operating point (user ruling, 2026-11-28): the screen
opens in the band form, and switching back to Threshold clears the band (undoably)."""

from __future__ import annotations

import time
from typing import Any

from playwright.sync_api import Page, expect

from tests.e2e.conftest import Server, open_single, shot


def _config(server: Server) -> dict[str, Any]:
    cfg: dict[str, Any] = server.api.get("/api/session").json()["config"]
    return cfg


def _wait_rev(server: Server, want: int) -> None:
    deadline = time.monotonic() + 15
    while server.rev() < want:
        assert time.monotonic() < deadline, f"revision stayed at {server.rev()}, wanted {want}"
        time.sleep(0.05)


def test_committed_band_is_shown_and_cleared(app: Page, server: Server) -> None:
    f = open_single(app, server, "D04")
    app.get_by_test_id("toggle-expert").check()
    app.get_by_test_id("form-band").check()
    rule = app.get_by_test_id("status-rule")
    rev = server.rev()
    edge = app.get_by_test_id("band-b")
    edge.focus()
    app.keyboard.press("ArrowRight")  # commits the band on keyup
    _wait_rev(server, rev + 1)
    band = server.api.get("/api/operating-point", params={"feature": f}).json()
    assert band["form"] == "band"
    expect(rule).to_have_text(band["rule"])

    # a reopened session shows the committed band, not the threshold
    app.reload()
    app.get_by_test_id("ranking-table").locator("tbody tr", has_text=f).first.click()
    expect(app.get_by_test_id("form-band")).to_be_checked(timeout=15_000)
    expect(rule).to_have_text(band["rule"], timeout=15_000)
    expect(app.get_by_test_id("band-lines")).to_be_visible()
    shot(app, "BANDS", "band-reopened")

    # back to Threshold: the band stops being the operating point
    app.get_by_test_id("form-threshold").click()  # the form changes once the band is cleared
    _wait_rev(server, rev + 2)
    expect(app.get_by_test_id("form-threshold")).to_be_checked(timeout=15_000)
    assert "band" not in (_config(server)["features"].get(f) or {})
    t = server.api.get("/api/operating-point", params={"feature": f}).json()
    assert t["form"] == "threshold"
    expect(rule).to_have_text(t["rule"], timeout=15_000)
    shot(app, "BANDS", "threshold-after-clear")

    # undo brings the band back, in the band form
    app.locator("h1").first.click()
    app.keyboard.press("Control+z")
    _wait_rev(server, rev + 3)
    expect(app.get_by_test_id("form-band")).to_be_checked(timeout=15_000)
    expect(rule).to_have_text(band["rule"], timeout=15_000)


def test_reopening_the_open_feature_keeps_its_result(app: Page, server: Server) -> None:
    """Clicking the open feature's ranking row cleared its result, and nothing reloaded it."""
    f = open_single(app, server, "D02")
    rule = app.get_by_test_id("status-rule")
    expect(rule).to_contain_text(f)
    app.get_by_test_id("ranking-table").locator("tbody tr", has_text=f).first.click()
    app.wait_for_timeout(500)
    expect(rule).to_contain_text(f)


def test_band_form_never_applies_a_criterion(app: Page, server: Server) -> None:
    """In the band form the criterion picker said "Apply", which committed a threshold over
    the band while the screen kept showing the band."""
    open_single(app, server, "D04")
    app.get_by_test_id("toggle-expert").check()
    app.get_by_test_id("form-band").check()
    expect(app.get_by_test_id("criterion-band-note")).to_be_visible()
    expect(app.get_by_test_id("criterion-apply")).to_have_count(0)
    app.get_by_test_id("form-threshold").click()
    expect(app.get_by_test_id("criterion-apply")).to_be_visible(timeout=15_000)
