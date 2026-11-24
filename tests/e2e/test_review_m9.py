"""M9 review fixes: one regression test per confirmed finding of the independent review."""

from __future__ import annotations

import time
from typing import Any

from playwright.sync_api import Page, expect

from tests.e2e.conftest import Server, acknowledge_all, open_single, walk_to


def _config(server: Server) -> dict[str, Any]:
    cfg: dict[str, Any] = server.api.get("/api/session").json()["config"]
    return cfg


def _wait_rev(server: Server, want: int) -> None:
    deadline = time.monotonic() + 15
    while server.rev() < want:
        assert time.monotonic() < deadline, f"revision stayed at {server.rev()}, wanted {want}"
        time.sleep(0.05)


def test_next_opens_after_a_drag_and_a_band_move(app: Page, server: Server) -> None:
    """Finding 1: a commit superseding an unanswered move left `loading` set for good,
    so guided Next stayed on "Checking for warnings" after any drag."""
    open_single(app, server, "D02")
    box = app.get_by_test_id("drag-surface").bounding_box()
    assert box
    y = box["y"] + box["height"] / 2
    app.mouse.move(box["x"] + box["width"] * 0.5, y)
    app.mouse.down()
    for i in range(30):  # no waits: the last move is still unanswered at pointerup
        app.mouse.move(box["x"] + box["width"] * (0.5 + i * 0.01), y)
    app.mouse.up()
    acknowledge_all(app)
    expect(app.get_by_test_id("btn-next")).to_be_enabled(timeout=15_000)
    app.get_by_test_id("form-band").check()
    edge = app.get_by_test_id("band-b")
    edge.focus()
    for _ in range(8):
        app.keyboard.down("ArrowRight")
    app.keyboard.up("ArrowRight")
    acknowledge_all(app)
    expect(app.get_by_test_id("btn-next")).to_be_enabled(timeout=15_000)
    expect(app.get_by_test_id("next-settling")).to_have_count(0)


def test_switching_feature_never_shows_the_previous_charts(app: Page, server: Server) -> None:
    """Finding 2: views kept the previous feature's data under the new title."""
    f = open_single(app, server, "D02")
    app.get_by_test_id("toggle-expert").check()
    rows = app.get_by_test_id("ranking-table").locator("tbody tr")
    other = rows.nth(1).locator("td").first.inner_text().split(" — ")[0]
    server.flags(delay_ms=2000)
    rows.nth(1).click()
    expect(app.locator("#single-title")).to_have_text(f"Single feature: {other}")
    # while f's answers are replaced, the panels show progress, never f's curves
    expect(app.get_by_test_id("roc-panel")).to_have_count(0)
    expect(app.get_by_test_id("distribution-panel")).to_have_count(0)
    expect(app.get_by_test_id("inline-progress").first).to_be_visible()
    server.flags(delay_ms=0)
    expect(app.get_by_test_id("roc-panel")).to_be_visible(timeout=30_000)
    expect(app.get_by_test_id("dist-part")).to_be_visible()
    assert f not in app.get_by_test_id("distribution-panel").locator("h2").inner_text()


def test_band_mode_change_recomputes_and_undo_restores_the_band(app: Page, server: Server) -> None:
    """Findings 3 and 4: the mode select did not recompute the band, and undo in band
    form left the undone band on screen."""
    f = open_single(app, server, "D02")
    app.get_by_test_id("toggle-expert").check()
    app.get_by_test_id("form-band").check()
    rule = app.get_by_test_id("status-rule")
    expect(rule).to_contain_text(f)
    rev = server.rev()
    edge = app.get_by_test_id("band-b")
    edge.focus()
    app.keyboard.press("ArrowRight")  # commit band A on keyup
    _wait_rev(server, rev + 1)
    rule_a = rule.inner_text()
    app.get_by_test_id("band-mode").select_option("outside")
    _wait_rev(server, rev + 2)
    assert _config(server)["features"][f]["band"]["mode"] == "outside"
    expect(rule).not_to_have_text(rule_a)
    band = server.api.post(
        "/api/band",
        json={
            "feature": f,
            **{k: _config(server)["features"][f]["band"][k] for k in ("mode", "a", "b")},
        },
    ).json()
    expect(rule).to_have_text(band["rule"])
    expect(app.get_by_test_id("cm-tp").locator(".cm-count")).to_contain_text(
        f"{band['confusion']['counts']['tp']:,}"
    )
    app.locator("h1").first.click()
    app.keyboard.press("Control+z")  # back to band A, inside
    _wait_rev(server, rev + 3)
    expect(rule).to_have_text(rule_a, timeout=15_000)
    expect(app.get_by_test_id("band-mode")).to_have_value("inside")
    expect(app.get_by_test_id("metric-cards")).to_be_visible()


def test_mode_switch_never_leaves_hidden_choices_active(app: Page, server: Server) -> None:
    """Findings 5 and 6: the picker showed a criterion not in effect; guided Split and
    model fitting sent expert choices that guided mode hides."""
    f = open_single(app, server, "D02")
    app.get_by_test_id("toggle-expert").check()
    rev = server.rev()
    app.get_by_test_id("criterion-select").select_option("max_mcc")
    app.get_by_test_id("criterion-apply").click()
    _wait_rev(server, rev + 1)
    app.get_by_test_id("toggle-expert").uncheck()
    select = app.get_by_test_id("criterion-select")
    expect(select).to_have_value("max_mcc")
    expect(select.locator("option:checked")).to_contain_text("set in expert mode")
    assert _config(server)["features"][f]["criterion"] == "max_mcc"
    # another feature shows its own criterion, not the last one applied elsewhere
    app.get_by_test_id("ranking-table").locator("tbody tr").nth(1).click()
    expect(app.get_by_test_id("criterion-select")).to_have_value("youden")

    # Split: expert picks random, guided confirms -> the split sent is stratified
    app.get_by_test_id("toggle-expert").check()
    app.get_by_test_id("step-split").click()
    app.get_by_test_id("split-mode").select_option("random")
    app.get_by_test_id("toggle-expert").uncheck()
    expect(app.get_by_test_id("split-mode-guided")).to_be_visible()
    expect(app.get_by_test_id("split-k")).to_have_count(0)
    confirm = app.get_by_test_id("confirm-split")
    expect(confirm).to_be_enabled(timeout=30_000)
    confirm.click()
    expect(app.get_by_test_id("split-version")).to_be_visible(timeout=30_000)
    assert _config(server)["split"]["config"]["mode"] == "stratified"


def test_quick_acknowledgements_and_mapping_edits_never_go_stale(app: Page, server: Server) -> None:
    """Findings 7 and 8: commits queued behind a refresh, and unqueued mapping writes,
    were sent with a revision the previous write had already replaced."""
    open_single(app, server, "D16")  # in-sample and wide-AUC warnings
    boxes = app.locator("[data-testid^=ack-warning-]")
    expect(boxes.nth(1)).to_be_visible(timeout=30_000)
    n = boxes.count()
    for i in range(n):  # as fast as the clicks go
        boxes.nth(i).click()
    expect(app.locator("[data-testid^=ack-warning-]:not(:checked)")).to_have_count(0)
    expect(app.get_by_test_id("banner")).to_have_count(0)
    assert len(server.api.get("/api/session").json()["acknowledged"]) == n

    app.get_by_test_id("toggle-expert").check()
    app.get_by_test_id("step-load").click()
    roles = _config(server)["mapping"]["roles"]
    feats = [c for c, r in roles.items() if r == "feature"][:2]
    for c in feats:
        app.get_by_test_id(f"role-{c}").select_option("ignore")
    for c in feats:
        expect(app.get_by_test_id(f"role-{c}")).to_have_value("ignore", timeout=15_000)
    deadline = time.monotonic() + 15
    while any(_config(server)["mapping"]["roles"][c] != "ignore" for c in feats):
        assert time.monotonic() < deadline, _config(server)["mapping"]["roles"]
        time.sleep(0.1)
    expect(app.get_by_test_id("banner")).to_have_count(0)


def test_another_session_clears_the_previous_analysis(app: Page, server: Server) -> None:
    """Finding 9: the status strip and feature carried over to another session."""
    f = open_single(app, server, "D02")
    expect(app.get_by_test_id("status-feature")).to_have_text(f)
    app.get_by_test_id("brand").click()
    app.get_by_test_id("home-synthetic").click()
    app.get_by_test_id("synthetic-D07").click()
    expect(app.get_by_test_id("topbar-dataset")).to_contain_text("D07", timeout=30_000)
    expect(app.get_by_test_id("status-strip")).to_have_count(0)
    walk_to(app, "single")
    expect(app.get_by_test_id("status-feature")).not_to_have_text(f, timeout=30_000)
