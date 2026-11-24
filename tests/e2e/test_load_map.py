"""M9-T06: load and map screen (REQ-10.2-02, REQ-4-04, REQ-4-12, REQ-4-17 UI)."""

from __future__ import annotations

import io
from pathlib import Path

import openpyxl
from playwright.sync_api import Page, expect

from tests.e2e.conftest import SYNTH, Server, shot


def _choose(app: Page, path: Path) -> None:
    app.get_by_test_id("home-load").wait_for()
    app.get_by_test_id("home-file").set_input_files(str(path))


def test_upload_csv_shows_preview_and_mapping(app: Page) -> None:
    _choose(app, SYNTH / "D02.csv")
    expect(app.get_by_test_id("screen-load")).to_be_visible()
    expect(app.get_by_test_id("preview").locator("tbody tr")).to_have_count(50)
    expect(app.get_by_test_id("mapping-table")).to_be_visible()
    expect(app.get_by_test_id("confirm-mapping")).to_be_enabled()
    shot(app, "M9-T06", "load-d02-light")


def test_multi_sheet_excel_asks_for_sheet(app: Page, tmp_path: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "notes"
    ws.append(["just", "notes"])
    ev = wb.create_sheet("events")
    ev.append(["label", "x"])
    for i in range(60):
        ev.append([i % 2, i * 0.5])
    path = tmp_path / "book.xlsx"
    wb.save(path)
    _choose(app, path)
    expect(app.get_by_test_id("sheet-picker")).to_be_visible()
    app.get_by_test_id("sheet-events").click()
    expect(app.get_by_test_id("mapping-table")).to_be_visible()
    expect(app.get_by_test_id("preview").locator("tbody tr")).to_have_count(50)


def test_swapping_positive_updates_counts(app: Page) -> None:
    _choose(app, SYNTH / "D02.csv")
    t, f = app.get_by_test_id("count-true"), app.get_by_test_id("count-false")
    expect(t).not_to_have_text("True —")
    before = (t.inner_text(), f.inner_text())
    app.get_by_test_id("swap-positive").click()
    expect(t).to_have_text(before[1].replace("False", "True"))
    expect(f).to_have_text(before[0].replace("True", "False"))


def test_three_valued_label_blocks_confirm(app: Page, tmp_path: Path) -> None:
    rows = ["label,x"] + [f"{['a', 'b', 'c'][i % 3]},{i}" for i in range(90)]
    path = tmp_path / "three.csv"
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    _choose(app, path)
    expect(app.get_by_test_id("confirm-mapping")).to_be_disabled()  # no label yet
    app.get_by_test_id("role-label").select_option("label")
    expect(app.get_by_test_id("confirm-mapping")).to_be_disabled()
    values = app.get_by_test_id("label-values")
    expect(values).to_contain_text("a: 30")
    expect(values).to_contain_text("c: 30")
    shot(app, "M9-T06", "load-three-valued-error")


def test_d13_warnings_and_handling(app: Page) -> None:
    _choose(app, SYNTH / "D13.csv")
    findings = app.get_by_test_id("findings")
    expect(findings).to_be_visible()
    expect(findings).to_contain_text("rows")
    expect(app.get_by_test_id("handling")).to_be_visible()
    confirm = app.get_by_test_id("confirm-mapping")
    expect(confirm).to_be_disabled()  # guided: warnings need acknowledging
    shot(app, "M9-T06", "load-d13-guided")
    select = app.get_by_test_id("handling").locator("select[data-testid^=missing-]").first
    feature = (select.get_attribute("data-testid") or "").removeprefix("missing-")
    select.select_option("impute_median")
    expect(app.get_by_test_id(f"missing-{feature}")).to_have_value("impute_median")
    for box in app.locator("[data-testid^=ack-]").all():
        box.check()
    expect(confirm).to_be_enabled()


def test_expert_mode_warnings_are_badges(app: Page) -> None:
    app.get_by_test_id("toggle-expert").check()
    _choose(app, SYNTH / "D13.csv")
    expect(app.get_by_test_id("findings")).to_be_visible()
    expect(app.locator("[data-testid^=ack-]")).to_have_count(0)
    expect(app.get_by_test_id("confirm-mapping")).to_be_enabled()
    shot(app, "M9-T06", "load-d13-expert")


def test_unreadable_file_shows_message_and_action(app: Page, tmp_path: Path) -> None:
    path = tmp_path / "broken.xlsx"
    path.write_bytes(b"this is not a workbook")
    _choose(app, path)
    err = app.get_by_test_id("error-state")
    expect(err).to_be_visible()
    expect(err.locator("p")).not_to_be_empty()
    shot(app, "M9-T06", "load-unreadable")


def test_loading_shows_inline_progress(app: Page, server: Server) -> None:
    server.flags(delay_ms=1500)
    app.get_by_test_id("home-file").set_input_files(str(SYNTH / "D02.csv"))
    expect(app.get_by_test_id("inline-progress")).to_be_visible(timeout=2000)
    expect(app.locator("[role=dialog]")).to_have_count(0)
    server.flags()
    expect(app.get_by_test_id("mapping-table")).to_be_visible(timeout=20_000)


def test_confirm_goes_to_profile(app: Page) -> None:
    _choose(app, SYNTH / "D02.csv")
    app.get_by_test_id("confirm-mapping").click()
    expect(app.get_by_test_id("screen-profile")).to_be_visible()


_ = io
