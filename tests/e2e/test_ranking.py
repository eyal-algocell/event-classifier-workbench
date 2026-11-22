"""M9-T08: ranking table (REQ-5.5-01..03 UI)."""

from __future__ import annotations

from playwright.sync_api import Page, expect

from ecw.core.format import format_sig3
from tests.e2e.conftest import Server, load_synthetic, shot


def _open(app: Page, server: Server, ds: str) -> None:
    load_synthetic(app, server, ds)
    app.get_by_test_id("step-single").click()
    expect(app.get_by_test_id("ranking-table")).to_be_visible(timeout=30_000)


def test_columns_and_rows_equal_api(app: Page, server: Server) -> None:
    _open(app, server, "D17")
    headers = app.get_by_test_id("ranking-table").locator("thead th")
    texts = [h.inner_text() for h in headers.all()]
    for want in (
        "Direction",
        "AUC [95% CI]",
        "pAUC",
        "KS",
        "TPR at FPR 10.0%",
        "Youden J (threshold)",
        "Missing %",
        "Classes",
    ):
        assert any(want in t for t in texts), (want, texts)
    rows = server.api.get("/api/ranking").json()["rows"]
    names = app.get_by_test_id("ranking-table").locator("tbody tr td:first-child")
    expect(names.first).to_contain_text(rows[0]["feature"])
    got = [n.split(" — ")[0] for n in names.all_inner_texts()]
    assert got == [r["feature"] for r in rows]
    table = app.get_by_test_id("ranking-table")
    auc_cells = table.locator("tbody tr td:nth-child(3)").all_inner_texts()
    for cell, r in zip(auc_cells, rows, strict=True):
        if r["auc_corrected"] is not None:
            assert cell.startswith(format_sig3(r["auc_corrected"]))
    shot(app, "M9-T08", "ranking-d17-guided")


def test_sortable_by_columns(app: Page, server: Server) -> None:
    _open(app, server, "D17")
    rows = server.api.get("/api/ranking").json()["rows"]
    usable = [r for r in rows if not r["excluded"]]
    table = app.get_by_test_id("ranking-table")
    table.get_by_test_id("sort-ks").click()
    want = [r["feature"] for r in sorted(usable, key=lambda r: -(r["ks"] or 0))]
    got = [t.split(" — ")[0] for t in table.locator("tbody tr td:first-child").all_inner_texts()]
    assert got[: len(want)] == want
    table.get_by_test_id("sort-missing").click()
    table.get_by_test_id("sort-missing").click()
    cells = table.locator("tbody tr td:nth-child(8)").all_inner_texts()
    miss = [float(t.rstrip("%")) for t in cells]
    usable_n = len(usable)
    assert miss[:usable_n] == sorted(miss[:usable_n])


def test_click_or_enter_opens_threshold_view(app: Page, server: Server) -> None:
    _open(app, server, "D02")
    table = app.get_by_test_id("ranking-table")
    third = table.locator("tbody tr").nth(2)
    name = third.locator("td").first.inner_text()
    third.click()
    expect(app.locator("#single-title")).to_have_text(f"Single feature: {name}")
    line = app.get_by_test_id("threshold-line")
    expect(line).to_have_attribute("aria-label", f"Threshold for {name}")
    table.locator("tbody tr").nth(3).focus()
    app.keyboard.press("Enter")
    fourth = table.locator("tbody tr").nth(3).locator("td").first.inner_text()
    expect(app.locator("#single-title")).to_have_text(f"Single feature: {fourth}")


def test_expert_pairwise_and_excluded_reason(app: Page, server: Server) -> None:
    _open(app, server, "D13")
    excluded = app.get_by_test_id("ranking-table").locator("tbody tr.greyed")
    expect(excluded).to_have_count(1)
    expect(excluded.get_by_test_id("excluded-reason")).to_be_visible()
    expect(app.get_by_test_id("pairwise")).to_have_count(0)
    app.get_by_test_id("toggle-expert").check()
    pw = app.get_by_test_id("pairwise")
    expect(pw).to_be_visible(timeout=30_000)
    api = server.api.get("/api/ranking", params={"pairwise": 5}).json()["pairwise"]
    expect(pw.locator("thead th")).to_have_count(len(api["features"]) + 1)
    shot(app, "M9-T08", "ranking-d13-expert")


def test_single_feature_screen_parts(app: Page, server: Server) -> None:
    """Spec §10.2: ranking, criterion, distribution, ROC, PR, matrix, cards, stability."""
    _open(app, server, "D02")
    for tid in (
        "ranking",
        "criterion-picker",
        "distribution-panel",
        "roc-panel",
        "pr-panel",
        "confusion-matrix",
        "metric-cards",
        "stability-panel",
    ):
        expect(app.get_by_test_id(tid)).to_be_visible(timeout=60_000)
