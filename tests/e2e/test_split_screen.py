"""M9-T14: split screen (REQ-10.2-05, REQ-7.2-01..03 UI, REQ-7.3-01..05 UI, REQ-7.1-07 UI,
REQ-2-05)."""

from __future__ import annotations

from pathlib import Path

from playwright.sync_api import Page, expect

from ecw.core.format import format_count
from tests.e2e.conftest import Server, load_synthetic, shot

LABELS = {"pass": "Pass", "warn": "Warning", "error": "Error", "not_applicable": "Not applicable"}


def _open(app: Page, server: Server, ds: str = "D02") -> None:
    load_synthetic(app, server, ds)
    app.get_by_test_id("step-split").click()
    expect(app.get_by_test_id("split-checklist")).to_be_visible(timeout=30_000)


def _preview(server: Server, shares: list[int]) -> dict:  # type: ignore[type-arg]
    return server.api.post(
        "/api/split", json={"mode": "stratified", "proportions": shares, "preview": True}
    ).json()


def test_default_bar(app: Page, server: Server) -> None:
    _open(app, server)
    p = _preview(server, [60, 20, 20])
    for name, part in zip(("train", "validation", "test"), p["parts"], strict=True):
        seg = app.get_by_test_id(f"segment-{name}")
        expect(seg).to_contain_text("60%" if name == "train" else "20%")
        expect(app.get_by_test_id(f"segment-{name}-rows")).to_have_text(
            f"{format_count(part['rows'])} rows"
        )
        expect(app.get_by_test_id(f"segment-{name}-prev")).to_contain_text("true")
    expect(app.get_by_test_id("part-histograms").locator("figure")).to_have_count(3)
    shot(app, "M9-T14", "split-default-guided")


def test_drag_divider_updates_counts(app: Page, server: Server) -> None:
    _open(app, server)
    bar = app.get_by_test_id("split-bar").bounding_box()
    assert bar
    div = app.get_by_test_id("divider-0").bounding_box()
    assert div
    y = div["y"] + div["height"] / 2
    app.mouse.move(div["x"] + div["width"] / 2, y)
    app.mouse.down()
    app.mouse.move(bar["x"] + bar["width"] * 0.71, y, steps=5)
    app.mouse.up()
    expect(app.get_by_test_id("divider-0")).to_have_attribute("aria-valuenow", "70")
    p = _preview(server, [70, 10, 20])
    expect(app.get_by_test_id("segment-train-rows")).to_have_text(
        f"{format_count(p['parts'][0]['rows'])} rows"
    )


def test_dividers_by_keyboard(app: Page, server: Server) -> None:
    _open(app, server)
    d1 = app.get_by_test_id("divider-1")
    d1.focus()
    app.keyboard.press("ArrowRight")
    expect(d1).to_have_attribute("aria-valuenow", "85")
    app.keyboard.press("End")
    expect(d1).to_have_attribute("aria-valuenow", "95")
    d0 = app.get_by_test_id("divider-0")
    d0.focus()
    for _ in range(10):
        app.keyboard.press("ArrowRight")
    expect(d0).to_have_attribute("aria-valuenow", "90")  # stops 5% before the other divider


def test_typed_shares_kept(app: Page, server: Server) -> None:
    _open(app, server)
    app.get_by_test_id("typed-train").fill("61")
    app.get_by_test_id("typed-validation").fill("19")
    expect(app.get_by_test_id("segment-train")).to_contain_text("61%")
    expect(app.get_by_test_id("segment-validation")).to_contain_text("19%")


def test_checklist_icons_and_text(app: Page, server: Server) -> None:
    _open(app, server)
    p = _preview(server, [60, 20, 20])
    for c in p["checks"]:
        item = app.get_by_test_id(f"check-{c['key']}")
        expect(item).to_have_attribute("data-status", c["status"])
        expect(item).to_contain_text(c["message"])
        expect(item.locator(".badge")).to_contain_text(LABELS[c["status"]])


def test_seed_shown_and_editable(app: Page, server: Server) -> None:
    _open(app, server)
    expect(app.get_by_test_id("split-seed")).to_have_text("Seed 20261120")
    app.get_by_test_id("seed-input").fill("4242")
    app.get_by_test_id("seed-set").click()
    expect(app.get_by_test_id("split-seed")).to_have_text("Seed 4242")
    expect(app.get_by_test_id("topbar-seed")).to_have_text("Seed 4242")


def test_modes_offered(app: Page, server: Server) -> None:
    _open(app, server)
    expect(app.get_by_test_id("split-mode-guided")).to_contain_text("Stratified")
    expect(app.get_by_test_id("split-mode")).to_have_count(0)
    app.get_by_test_id("toggle-expert").check()
    options = app.get_by_test_id("split-mode").locator("option")
    expect(options).to_have_count(6)
    grouped = app.get_by_test_id("split-mode").locator("option[value=grouped]")
    expect(grouped).to_be_disabled()
    expect(grouped).to_contain_text("map a group column first")
    for planned in ("time_ordered", "manual"):
        opt = app.get_by_test_id("split-mode").locator(f"option[value={planned}]")
        expect(opt).to_be_disabled()
        expect(opt).to_contain_text("planned")
    app.get_by_test_id("split-mode").select_option("kfold")
    expect(app.get_by_test_id("split-k")).to_be_visible()
    shot(app, "M9-T14", "split-expert")


def test_confirm_split(app: Page, server: Server) -> None:
    _open(app, server)
    app.get_by_test_id("confirm-split").click()
    expect(app.get_by_test_id("topbar-split")).to_have_text("Split v1", timeout=15_000)
    expect(app.get_by_test_id("split-version")).to_have_text("Confirmed split v1")
    assert server.api.get("/api/session").json()["split_version"] == 1


def test_error_check_disables_confirm(app: Page, tmp_path: Path) -> None:
    # 40 events per class pass V3; a 5% part then holds only 2 of each: below 5, an error
    rows = ["label,x"] + [f"{i % 2},{i}" for i in range(80)]
    path = tmp_path / "small.csv"
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    app.get_by_test_id("home-file").set_input_files(str(path))
    expect(app.get_by_test_id("mapping-table")).to_be_visible()
    app.get_by_test_id("step-split").click()
    expect(app.get_by_test_id("split-checklist")).to_be_visible(timeout=30_000)
    app.get_by_test_id("typed-train").fill("90")
    app.get_by_test_id("typed-validation").fill("5")
    app.get_by_test_id("typed-test").fill("5")
    expect(app.get_by_test_id("check-min_class_counts")).to_have_attribute("data-status", "error")
    expect(app.get_by_test_id("confirm-split")).to_be_disabled()
    expect(app.get_by_test_id("confirm-blocked")).to_be_visible()
    shot(app, "M9-T14", "split-error")
