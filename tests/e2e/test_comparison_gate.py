"""M9-T16: comparison panel and test gate (REQ-8.6-01..04 UI, REQ-7.4-01..03 UI, REQ-10.2-08,
REQ-8.5-02 UI, REQ-8.5-04 UI)."""

from __future__ import annotations

import json
from pathlib import Path

from playwright.sync_api import Page, expect

from ecw.core.format import format_rate, format_sig3
from tests.e2e.conftest import Server, load_synthetic, shot, start_server, stop_server


def _analysis(server: Server) -> None:
    server.api.post("/api/dataset/synthetic", json={"id": "D07"}).raise_for_status()
    server.api.post(
        "/api/split", json={"mode": "stratified", "confirm": True, "revision": server.rev()}
    ).raise_for_status()
    server.api.post(
        "/api/model/fit",
        json={
            "family": "logistic",
            "features": ["f1", "f2"],
            "settings": {"C": 1.0},
            "revision": server.rev(),
        },
    ).raise_for_status()


def _open(app: Page, server: Server) -> None:
    load_synthetic(app, server, "D07")
    server.api.post(
        "/api/split", json={"mode": "stratified", "confirm": True, "revision": server.rev()}
    ).raise_for_status()
    server.api.post(
        "/api/model/fit",
        json={
            "family": "logistic",
            "features": ["f1", "f2"],
            "settings": {"C": 1.0},
            "revision": server.rev(),
        },
    ).raise_for_status()
    app.reload()
    app.get_by_test_id("step-combine").click()
    expect(app.get_by_test_id("comparison")).to_be_visible(timeout=60_000)


def test_table_and_verdict_equal_api(app: Page, server: Server) -> None:
    _open(app, server)
    comp = server.api.get("/api/models").json()["comparison"]
    expect(app.get_by_test_id("verdict")).to_have_text(comp["verdict"])
    rows = app.get_by_test_id("comparison-table").locator("tbody tr")
    expect(rows).to_have_count(len(comp["rows"]))
    for i, r in enumerate(comp["rows"]):
        expect(rows.nth(i)).to_contain_text(format_sig3(r["auc"]))
        expect(rows.nth(i)).to_contain_text(format_sig3(r["pauc"]))


def test_roc_overlay(app: Page, server: Server) -> None:
    _open(app, server)
    comp = server.api.get("/api/models").json()["comparison"]
    roc = app.get_by_test_id("comparison-roc")
    for i in range(len(comp["roc"])):
        expect(roc.get_by_test_id(f"curve-{i}")).to_have_count(1)
    shot(app, "M9-T16", "comparison-d07")


def test_no_test_numbers_before_evaluation(app: Page, server: Server, tmp_path: Path) -> None:
    throwaway = start_server(tmp_path / "throwaway_home")
    try:
        _analysis(throwaway)
        res = throwaway.api.post(
            "/api/model/evaluate",
            json={"config_name": "x", "target": {"model": "m1"}, "revision": throwaway.rev()},
        ).json()
    finally:
        stop_server(throwaway)
    cards = {c["key"]: c["value"] for c in res["results"]["metrics"]}
    secrets = {
        format_sig3(res["results"]["auc"]),
        format_rate(cards["tpr"], "guided"),
        format_rate(cards["fpr"], "guided"),
    }
    _open(app, server)
    text = app.locator("body").inner_text()
    assert not [s for s in secrets if s in text], secrets
    # the gate in action: name, evaluate, then the Test numbers appear (formats match)
    app.get_by_test_id("evaluate-test").click()
    app.get_by_test_id("config-name").fill("LR f1+f2")
    app.get_by_test_id("config-name-ok").click()
    log = app.get_by_test_id("test-log")
    expect(log).to_contain_text("LR f1+f2", timeout=30_000)
    expect(log).to_contain_text(format_sig3(res["results"]["auc"]))
    expect(log).to_contain_text(format_rate(cards["tpr"], "guided"))


def test_gate_in_both_modes(app: Page, server: Server) -> None:
    _open(app, server)
    for mode in ("guided", "expert"):
        if mode == "expert":
            app.get_by_test_id("toggle-expert").check()
        gate = app.get_by_test_id("test-gate")
        n = len(server.api.get("/api/test-log").json()["entries"])
        gate.get_by_test_id("evaluate-test").click()
        expect(gate.get_by_test_id("config-name-ok")).to_be_disabled()  # a name is required
        gate.get_by_test_id("config-name").fill(f"run in {mode}")
        gate.get_by_test_id("config-name-ok").click()
        expect(gate.get_by_test_id("evaluate-test")).to_have_text(
            f"Evaluate on test ({n + 1})", timeout=30_000
        )
        expect(gate.get_by_test_id("repeat-warning")).to_be_visible()
        expect(gate.get_by_test_id(f"test-log-{n + 1}")).to_contain_text(f"run in {mode}")
    shot(app, "M9-T16", "test-gate-expert")


def test_rounding_and_export(app: Page, server: Server) -> None:
    _open(app, server)
    panel = app.get_by_test_id("rounding")
    panel.get_by_test_id("rounding-digits").select_option("1")
    r = server.api.get("/api/model/m1/rounding", params={"digits": 1}).json()
    expect(panel.get_by_test_id("rounded-formula")).to_have_text(r["formula"])
    with app.expect_download() as dl:
        app.get_by_test_id("export-json").first.click()
    d = json.loads(Path(dl.value.path()).read_text(encoding="utf-8"))
    assert d["kind"] == "linear" and d["features"] == ["f1", "f2"]
    with app.expect_download() as dl2:
        app.get_by_test_id("export-python").first.click()
    assert "def predict(row):" in Path(dl2.value.path()).read_text(encoding="utf-8")
