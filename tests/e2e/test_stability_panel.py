"""M9-T13: stability panel and Refine (REQ-9.2-01, REQ-9.2-02 UI, REQ-9.1-04, REQ-2-07)."""

from __future__ import annotations

import time

from playwright.sync_api import Page, expect

from tests.e2e.conftest import Server, open_single, shot


def _unc(server: Server, f: str) -> dict:  # type: ignore[type-arg]
    """The API's intervals for f. The screen asks for the same intervals at the same time,
    and the newest request wins (409 superseded), so ask again as the frontend does."""
    for attempt in range(10):
        r = server.api.post("/api/uncertainty", json={"target": {"feature": f}})
        if r.status_code == 409 and r.json()["error"]["code"] == "superseded":
            time.sleep(0.2 * (attempt + 1))
            continue
        assert r.status_code == 200, r.text
        return r.json()  # type: ignore[no-any-return]
    raise AssertionError("uncertainty request kept being superseded")


def test_panel_matches_api(app: Page, server: Server) -> None:
    f = open_single(app, server, "D02")
    u = _unc(server, f)
    verdict = app.get_by_test_id("stability-verdict")
    expect(verdict).to_have_text(u["stability"]["text"], timeout=60_000)
    assert u["stability"]["text"].startswith("Stable")
    expect(app.get_by_test_id("stability-hist")).to_be_visible()
    expect(app.get_by_test_id("range-threshold")).to_contain_text("95% threshold range")
    expect(app.get_by_test_id("range-tpr")).to_contain_text("TPR")
    expect(app.get_by_test_id("range-fpr")).to_contain_text("FPR")
    shot(app, "M9-T13", "stability-d02")


def test_d16_reads_unstable(app: Page, server: Server) -> None:
    f = open_single(app, server, "D16")
    u = _unc(server, f)
    assert u["stability"]["text"].startswith("Unstable")
    expect(app.get_by_test_id("stability-verdict")).to_have_text(
        u["stability"]["text"], timeout=60_000
    )
    shot(app, "M9-T13", "stability-d16")


def test_refine_progress_and_result(app: Page, server: Server) -> None:
    open_single(app, server, "D02")
    expect(app.get_by_test_id("stability-B")).to_have_text("B = 200", timeout=60_000)
    app.get_by_test_id("refine").click()
    expect(app.get_by_test_id("inline-progress")).to_be_visible()
    expect(app.get_by_test_id("progress-cancel")).to_be_visible()
    expect(app.locator("[role=dialog]")).to_have_count(0)
    expect(app.get_by_test_id("stability-B")).to_have_text("B = 2,000", timeout=120_000)


def test_refine_cancel(app: Page, server: Server) -> None:
    open_single(app, server, "D17")
    expect(app.get_by_test_id("stability-B")).to_have_text("B = 200", timeout=90_000)
    app.get_by_test_id("refine").click()
    app.get_by_test_id("progress-cancel").click()
    expect(app.get_by_test_id("refine-cancelled")).to_be_visible(timeout=10_000)
    expect(app.get_by_test_id("stability-B")).to_have_text("B = 200")


def test_expert_statistics_controls(app: Page, server: Server) -> None:
    open_single(app, server, "D02")
    expect(app.get_by_test_id("stability-expert")).to_have_count(0)
    app.get_by_test_id("toggle-expert").check()
    ex = app.get_by_test_id("stability-expert")
    expect(ex).to_contain_text("Resamples: 200", timeout=60_000)
    expect(ex).to_contain_text("pAUC range: FPR ≤ 10.0%")


def test_widened_footnote_follows_api(app: Page, server: Server) -> None:
    f = open_single(app, server, "D16")
    u = _unc(server, f)
    widened = any(b["widened"] for b in [*u["fixed"].values(), *u["curve"].values()])
    expect(app.get_by_test_id("stability-verdict")).to_be_visible(timeout=60_000)
    expect(app.get_by_test_id("widened-footnote")).to_have_count(1 if widened else 0)
