"""M9-T18: error table and slices (REQ-9.3-01..05 UI, REQ-9.4-02, REQ-9.4-03 UI)."""

from __future__ import annotations

import csv
import io
from pathlib import Path

from playwright.sync_api import Page, expect

from tests.e2e.conftest import Server, load_synthetic, shot


def _open(app: Page, server: Server, ds: str = "D07") -> None:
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
            "family": "logistic",
            "features": feats,
            "settings": {"C": 1.0},
            "revision": server.rev(),
        },
    ).raise_for_status()
    app.reload()
    app.get_by_test_id("step-combine").click()
    expect(app.get_by_test_id("error-table")).to_be_visible(timeout=60_000)


def test_tabs_counts_and_order(app: Page, server: Server) -> None:
    _open(app, server)
    page = server.api.get(
        "/api/errors", params={"target": "model:m1", "part": "validation", "tab": "fp", "limit": 10}
    ).json()
    for tab, label in (
        ("fp", "False positives"),
        ("fn", "False negatives"),
        ("near", "Near misses"),
        ("all", "All"),
    ):
        expect(app.get_by_test_id(f"errors-tab-{tab}")).to_contain_text(
            f"{label} ({page['counts'][tab]:,})"
        )
    rows = app.get_by_test_id("errors-grid").get_by_test_id("error-row")
    expect(rows.first).to_have_attribute("data-row-id", str(page["rows"][0]["row_id"]))
    ids = [rows.nth(i).get_attribute("data-row-id") for i in range(5)]
    assert ids == [str(r["row_id"]) for r in page["rows"][:5]]  # sorted by |margin| (API)
    expect(rows.first.get_by_test_id("contribution-bar")).to_be_visible()
    shot(app, "M9-T18", "errors-d07")


def test_csv_export_ids_equal_api(app: Page, server: Server) -> None:
    _open(app, server)
    with app.expect_download() as dl:
        app.get_by_test_id("errors-csv").click()
    text = Path(dl.value.path()).read_text(encoding="utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    api = server.api.get(
        "/api/errors",
        params={"target": "model:m1", "part": "validation", "tab": "fp", "limit": 1000},
    ).json()
    assert [r[0] for r in rows[1:]] == [str(r["row_id"]) for r in api["rows"]]


def test_virtualized_scroll_and_keyboard(app: Page, server: Server) -> None:
    _open(app, server, "D17")
    app.get_by_test_id("errors-tab-all").click()
    total = server.api.get(
        "/api/errors", params={"target": "model:m1", "part": "validation", "tab": "all", "limit": 1}
    ).json()["total"]
    scroll = app.get_by_test_id("errors-scroll")
    expect(scroll.get_by_test_id("error-row").first).not_to_have_attribute("data-row-id", "")
    rendered = scroll.get_by_test_id("error-row").count()
    assert rendered < 60 < total  # only the visible window is in the DOM
    height_before = scroll.evaluate("e => e.scrollHeight")
    scroll.evaluate("e => { e.scrollTop = e.scrollHeight / 2; }")
    app.wait_for_timeout(800)
    assert scroll.evaluate("e => e.scrollHeight") == height_before  # no layout shift
    mid = scroll.get_by_test_id("error-row").nth(10)
    expect(mid).not_to_have_attribute("data-row-id", "")
    scroll.focus()
    app.keyboard.press("ArrowDown")
    expect(scroll.locator(".vrow.focused")).to_have_count(1)


def test_slices_flagged_first_and_greyed(app: Page, server: Server) -> None:
    _open(app, server, "D17")
    feats = [
        r["feature"] for r in server.api.get("/api/ranking").json()["rows"] if not r["excluded"]
    ]
    app.get_by_test_id("slices-feature").select_option(feats[0])
    api = server.api.get("/api/slices", params={"target": "model:m1", "feature": feats[0]}).json()[
        "slices"
    ]
    rows = app.get_by_test_id("slices-table").get_by_test_id("slice-row")
    expect(rows).to_have_count(len(api))
    flags = [r.get_attribute("data-flagged") for r in rows.all()]
    assert flags == sorted(flags, reverse=True)  # flagged slices first
    for r, s in zip(rows.all(), api, strict=True):
        assert (r.get_attribute("data-flagged") == "1") == (s["tpr_flag"] or s["fpr_flag"])
        assert (r.get_attribute("data-greyed") == "1") == s["greyed"]
        if s["tpr_flag"] or s["fpr_flag"]:
            assert "⚑" in r.inner_text()
    shot(app, "M9-T18", "slices-d17")
