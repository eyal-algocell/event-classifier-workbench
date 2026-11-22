"""M9-T12: criterion picker (REQ-5.3-12, REQ-5.3-13 UI, REQ-5.4-07, REQ-2-04)."""

from __future__ import annotations

from pathlib import Path

from playwright.sync_api import Page, expect

from tests.e2e.conftest import Server, api_threshold, open_single, shot

GUIDED = ["Balanced (Youden J)", "Target false-alarm rate", "Target catch rate"]


def test_presets_by_mode(app: Page, server: Server) -> None:
    open_single(app, server)
    options = app.get_by_test_id("criterion-select").locator("option")
    expect(options).to_have_text(GUIDED)
    app.get_by_test_id("toggle-expert").check()
    expect(options).to_have_count(11)
    app.get_by_test_id("criterion-select").select_option("min_cost")
    expect(app.get_by_test_id("param-c_fp")).to_be_visible()
    expect(app.get_by_test_id("param-c_fn")).to_be_visible()
    shot(app, "M9-T12", "criterion-expert-cost")


def test_parameters_follow_criterion(app: Page, server: Server) -> None:
    open_single(app, server)
    app.get_by_test_id("toggle-expert").check()
    sel = app.get_by_test_id("criterion-select")
    expected = {
        "youden": [],
        "target_fpr": ["alpha"],
        "target_tpr": ["beta"],
        "target_precision": ["p", "prevalence"],
        "max_fbeta": ["beta"],
        "min_cost": ["c_fp", "c_fn", "prevalence"],
    }
    for crit, params in expected.items():
        sel.select_option(crit)
        got = app.get_by_test_id("criterion-picker").locator("input[data-testid^=param-]")
        expect(got).to_have_count(len(params))
        for p in params:
            expect(app.get_by_test_id(f"param-{p}")).to_be_visible()


def test_apply_target_fpr_equals_api(app: Page, server: Server) -> None:
    f = open_single(app, server)
    app.get_by_test_id("criterion-select").select_option("target_fpr")
    app.get_by_test_id("param-alpha").fill("0.02")
    app.get_by_test_id("criterion-apply").click()
    want = server.api.post(
        "/api/threshold", json={"feature": f, "criterion": "target_fpr", "params": {"alpha": 0.02}}
    ).json()
    expect(app.get_by_test_id("status-rule")).to_have_text(want["rule"])
    assert api_threshold(server, f)["criterion"] == "target_fpr"


def test_invalid_parameter_sends_nothing(app: Page, server: Server) -> None:
    open_single(app, server)
    app.get_by_test_id("criterion-select").select_option("target_fpr")
    sent: list[str] = []
    app.on("request", lambda r: sent.append(r.url) if r.url.endswith("/api/threshold") else None)
    app.get_by_test_id("param-alpha").fill("abc")
    expect(app.get_by_test_id("param-alpha-error")).to_be_visible()
    expect(app.get_by_test_id("criterion-apply")).to_be_disabled()
    app.get_by_test_id("param-alpha").fill("1.5")
    expect(app.get_by_test_id("param-alpha-error")).to_be_visible()
    assert sent == []


def test_reset_to_criterion(app: Page, server: Server) -> None:
    f = open_single(app, server)
    optimum = api_threshold(server, f)["index"]
    app.get_by_test_id("threshold-line").focus()
    app.keyboard.press("Shift+ArrowRight")
    reset = app.get_by_test_id("reset-criterion")
    expect(reset).to_be_visible(timeout=15_000)
    reset.click()
    expect(reset).to_have_count(0, timeout=15_000)
    assert api_threshold(server, f)["index"] == optimum


def test_unreachable_target_offers_nearest(app: Page, server: Server, tmp_path: Path) -> None:
    rows = ["label,x"] + [f"{i % 2},{i}" for i in range(80)] + ["0,1000"]
    path = tmp_path / "u.csv"
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    app.get_by_test_id("home-file").set_input_files(str(path))
    expect(app.get_by_test_id("mapping-table")).to_be_visible()
    app.get_by_test_id("step-single").click()
    app.get_by_test_id("threshold-line").wait_for(timeout=30_000)
    app.get_by_test_id("criterion-select").select_option("target_fpr")
    app.get_by_test_id("param-alpha").fill("0.001")
    app.get_by_test_id("criterion-apply").click()
    msg = app.get_by_test_id("unmet-message")
    expect(msg).to_be_visible(timeout=15_000)
    near = app.get_by_test_id("use-nearest")
    expect(near).to_contain_text("Use nearest achievable (")
    shot(app, "M9-T12", "criterion-unreachable")
    near.click()
    expect(msg).to_have_count(0, timeout=15_000)
    t = api_threshold(server, "x")
    assert t["criterion"] == "manual"
