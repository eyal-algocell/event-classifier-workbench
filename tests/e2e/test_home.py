"""M9-T05: home screen (REQ-10.2-01)."""

from __future__ import annotations

from playwright.sync_api import Page, expect

from tests.e2e.conftest import Server, shot


def test_empty_home_offers_three_starts(app: Page) -> None:
    expect(app.get_by_test_id("screen-home")).to_be_visible()
    load = app.get_by_test_id("home-load")
    expect(load).to_have_text("Load file")
    expect(load).to_have_class("primary")
    expect(app.get_by_test_id("home-synthetic")).to_have_text("Try a synthetic dataset")
    expect(app.get_by_test_id("home-walkthrough")).to_have_text("Start walkthrough")
    expect(app.get_by_test_id("home-recent")).to_have_count(0)
    shot(app, "M9-T05", "home-empty-light")


def test_synthetic_dataset_lands_on_load_and_map(app: Page) -> None:
    app.get_by_test_id("home-synthetic").click()
    app.get_by_test_id("synthetic-D02").click()
    expect(app.get_by_test_id("screen-load")).to_be_visible()
    expect(app.get_by_test_id("mapping-table")).to_be_visible()
    expect(app.get_by_test_id("positive-value")).not_to_have_text("—")
    expect(app.get_by_test_id("topbar-dataset")).to_contain_text("D02")


def test_recent_sessions_listed_and_open(app: Page, server: Server) -> None:
    server.api.post("/api/dataset/synthetic", json={"id": "D07"}).raise_for_status()
    sid = server.api.get("/api/session").json()["session_id"]
    server.api.post("/api/dataset/synthetic", json={"id": "D02"}).raise_for_status()
    app.get_by_test_id("brand").click()
    app.reload()
    app.get_by_test_id("brand").click()
    recent = app.get_by_test_id("home-recent")
    expect(recent).to_be_visible()
    expect(recent.locator("tbody tr")).to_have_count(2)
    expect(recent).to_contain_text("D07")
    expect(recent).to_contain_text("5,000")
    shot(app, "M9-T05", "home-recent")
    app.get_by_test_id(f"recent-{sid}").click()
    expect(app.get_by_test_id("topbar-dataset")).to_contain_text("D07")
