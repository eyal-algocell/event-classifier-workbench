"""M10-T09: Report screen (REQ-10.2-07, REQ-10.1-01 Generate report)."""

from __future__ import annotations

import json
from pathlib import Path

from playwright.sync_api import Page, expect

from tests.e2e.conftest import Server, load_synthetic, shot
from tests.report.scenarios import standard

OPTIONAL = ("screening", "models", "errors", "glossary")
FIXED = ("summary", "data", "split", "operating_point", "test_log", "reproducibility")


def test_preview_toggles_export(app: Page, server: Server, tmp_path: Path) -> None:
    standard(server.api, "D07", n_model_features=2)  # type: ignore[arg-type]
    app.reload()
    app.wait_for_selector("[data-testid=shell]")
    app.get_by_test_id("toggle-expert").check()
    app.get_by_test_id("btn-report").click()  # "Generate report" opens the screen
    expect(app.get_by_test_id("screen-report")).to_be_visible()
    expect(app.get_by_test_id("report-preview-image").first).to_be_visible(timeout=120_000)
    for key in OPTIONAL:
        expect(app.get_by_test_id(f"report-toggle-{key}")).to_be_enabled()
    for key in FIXED:
        toggle = app.get_by_test_id(f"report-toggle-{key}")
        expect(toggle).to_be_disabled()
        expect(toggle).to_be_checked()
    expect(app.locator("[data-testid^=report-note-]")).to_have_count(10)
    shot(app, "M10-T09", "report-screen")

    app.get_by_test_id("report-note-split").fill("Checked with the data owner <ok>")
    app.get_by_test_id("report-author").fill("A. Engineer")
    app.get_by_test_id("report-toggle-screening").uncheck()
    expect(app.get_by_test_id("report-note-screening")).to_have_count(0)
    with app.expect_download() as d:
        app.get_by_test_id("export-html").click()
    html_path = tmp_path / d.value.suggested_filename
    d.value.save_as(html_path)
    assert html_path.suffix == ".html"
    html = html_path.read_text(encoding="utf-8")
    assert 'data-section="screening"' not in html
    assert "Author note" in html and "Checked with the data owner &lt;ok&gt;" in html
    assert "A. Engineer" in html

    with app.expect_download() as d:
        app.get_by_test_id("export-json").click()
    json_path = tmp_path / d.value.suggested_filename
    d.value.save_as(json_path)
    doc = json.loads(json_path.read_text(encoding="utf-8"))
    assert "screening" not in doc["report"]["sections"] and doc["classifier"]["kind"] == "linear"

    with app.expect_download(timeout=180_000) as d:
        app.get_by_test_id("export-pdf").click()
    pdf_path = tmp_path / d.value.suggested_filename
    d.value.save_as(pdf_path)
    assert pdf_path.suffix == ".pdf" and pdf_path.read_bytes()[:5] == b"%PDF-"


def test_report_empty_state_explains_what_is_missing(app: Page, server: Server) -> None:
    load_synthetic(app, server, "D07")  # loaded, but no operating point chosen
    app.get_by_test_id("toggle-expert").check()
    app.get_by_test_id("step-report").click()
    empty = app.get_by_test_id("report-needs-threshold")
    expect(empty).to_be_visible(timeout=60_000)
    expect(empty).to_contain_text("Set an operating point first")
    shot(app, "M10-T09", "report-empty")
    empty.get_by_test_id("goto-single").click()
    expect(app.get_by_test_id("step-single")).to_have_attribute("aria-current", "step")
