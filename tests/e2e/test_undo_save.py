"""M9-T21: undo, redo, save (REQ-10.4-04 UI, REQ-10.1-01 controls, REQ-14.6-05,
REQ-14.6-06)."""

from __future__ import annotations

import json
import random
import shutil
from pathlib import Path

from playwright.sync_api import Page, expect

from tests.e2e.conftest import (
    Server,
    load_synthetic,
    open_single,
    shot,
    start_server,
    stop_server,
    walk_to,
)


def _config(server: Server) -> str:
    return json.dumps(server.api.get("/api/session").json()["config"], sort_keys=True)


def _wait_revision(app: Page, server: Server, want: int) -> None:
    for _ in range(150):
        if server.rev() == want:
            return
        app.wait_for_timeout(100)
    raise AssertionError(f"revision stayed at {server.rev()}, wanted {want}")


def _move_threshold(app: Page, presses: int = 1, key: str = "ArrowRight") -> None:
    app.get_by_test_id("threshold-line").focus()
    for _ in range(presses):
        app.keyboard.press(key)


def _off_inputs(app: Page) -> None:
    """Shortcuts are ignored inside text fields; put focus on the page itself."""
    app.locator("h1").first.click()


def test_undo_redo_buttons_and_keys(app: Page, server: Server) -> None:
    open_single(app, server, "D02")
    undo, redo = app.get_by_test_id("btn-undo"), app.get_by_test_id("btn-redo")
    expect(undo).to_be_disabled()
    expect(redo).to_be_disabled()
    rule = app.get_by_test_id("status-rule")
    start = rule.inner_text()
    rev = server.rev()
    _move_threshold(app)
    _wait_revision(app, server, rev + 1)
    moved = rule.inner_text()
    assert moved != start
    expect(undo).to_be_enabled()
    expect(redo).to_be_disabled()  # at the end of history
    _off_inputs(app)
    app.keyboard.press("Control+z")
    expect(rule).to_have_text(start, timeout=15_000)
    expect(undo).to_be_disabled()  # back at the start
    expect(redo).to_be_enabled()
    app.keyboard.press("Control+Shift+z")
    expect(rule).to_have_text(moved, timeout=15_000)
    expect(redo).to_be_disabled()
    undo.click()
    expect(rule).to_have_text(start, timeout=15_000)
    redo.click()
    expect(rule).to_have_text(moved, timeout=15_000)


def _random_action(
    rng: random.Random, server: Server, features: list[str], active: set[str]
) -> str:
    kind = rng.choice(["mapping", "handling", "split", "threshold"])
    rev = server.rev()
    if kind == "mapping":
        mapping = server.api.get("/api/dataset").json()["mapping"]
        f = rng.choice(features)
        if f in active and len(active) > 2:
            mapping["roles"][f] = "ignore"
            active.discard(f)
        else:
            mapping["roles"][f] = "feature"
            active.add(f)
        r = server.api.put("/api/mapping", json={"revision": rev, "mapping": mapping})
    elif kind == "handling":
        f = rng.choice(sorted(active))
        policy = rng.choice(["exclude", "impute_median"])
        handling = {"missing": {f: policy}}
        r = server.api.put("/api/handling", json={"revision": rev, "handling": handling})
    elif kind == "split":
        shares = rng.choice([(60, 20, 20), (70, 15, 15), (50, 25, 25)])
        body = {"mode": "stratified", "proportions": shares, "confirm": True, "revision": rev}
        r = server.api.post("/api/split", json=body)
    else:
        body = {
            "feature": rng.choice(sorted(active)),
            "criterion": "manual",
            "index": rng.randint(5, 400),
            "commit": True,
            "revision": rev,
        }
        r = server.api.post("/api/threshold", json=body)
    assert r.status_code == 200, (kind, r.text)
    return kind


def test_undo_redo_20_random_actions(app: Page, server: Server) -> None:
    """REQ-14.6-05: 20 undos give the starting config, 20 redos the final one."""
    load_synthetic(app, server, "D07")
    mapping = server.api.get("/api/dataset").json()["mapping"]
    features = sorted(c for c, role in mapping["roles"].items() if role == "feature")
    start = _config(server)
    before_undo = server.api.get("/api/session").json()["can_undo"]
    rng = random.Random(20261123)
    active = set(features)
    kinds = [_random_action(rng, server, features, active) for _ in range(20)]
    assert set(kinds) == {"mapping", "handling", "split", "threshold"}, kinds
    end = _config(server)
    assert end != start
    app.reload()
    app.wait_for_selector("[data-testid=shell]")
    _off_inputs(app)
    rev = server.rev()
    for i in range(20):
        expect(app.get_by_test_id("btn-undo")).to_be_enabled()
        app.keyboard.press("Control+z")
        _wait_revision(app, server, rev + i + 1)
    assert _config(server) == start  # empty diff
    if not before_undo:
        expect(app.get_by_test_id("btn-undo")).to_be_disabled()
    rev = server.rev()
    for i in range(20):
        expect(app.get_by_test_id("btn-redo")).to_be_enabled()
        app.keyboard.press("Control+Shift+z")
        _wait_revision(app, server, rev + i + 1)
    assert _config(server) == end
    expect(app.get_by_test_id("btn-redo")).to_be_disabled()


def test_slider_drag_is_one_undo_step(app: Page, server: Server) -> None:
    open_single(app, server, "D02")
    before = _config(server)
    surface = app.get_by_test_id("drag-surface")
    surface.scroll_into_view_if_needed()
    box = surface.bounding_box()
    assert box is not None
    y = box["y"] + box["height"] / 2
    rev = server.rev()
    app.mouse.move(box["x"] + box["width"] * 0.5, y)
    app.mouse.down()
    for frac in (0.52, 0.56, 0.6, 0.64, 0.68, 0.72, 0.76, 0.8):  # one gesture, many positions
        app.mouse.move(box["x"] + box["width"] * frac, y)
        app.wait_for_timeout(30)
    app.mouse.up()
    _wait_revision(app, server, rev + 1)
    app.wait_for_timeout(500)
    assert server.rev() == rev + 1  # one commit for the whole drag
    assert _config(server) != before
    _off_inputs(app)
    app.keyboard.press("Control+z")
    _wait_revision(app, server, rev + 2)
    assert _config(server) == before


def test_autosave_indicator(app: Page, server: Server) -> None:
    open_single(app, server, "D02")
    indicator = app.get_by_test_id("save-indicator")
    expect(indicator).to_have_text("Saved")
    path = Path(server.api.post("/api/session/save").json()["path"])
    server.flags(delay_ms=1500)
    _move_threshold(app)
    expect(indicator).to_have_text("Saving…")
    expect(indicator).to_have_text("Saved", timeout=15_000)
    server.flags(delay_ms=0)
    # a write that cannot reach the disk: session.json replaced by a folder
    path.unlink()
    path.mkdir()
    _move_threshold(app)
    expect(indicator).to_contain_text("Not saved — ", timeout=15_000)
    expect(indicator).to_contain_text("writable")
    shot(app, "M9-T21", "not-saved")
    shutil.rmtree(path)
    _move_threshold(app)
    expect(indicator).to_have_text("Saved", timeout=15_000)
    assert json.loads(path.read_text(encoding="utf-8"))["config"]


VISIBLE_SINGLE = ("ranking-table", "metric-cards", "confusion-matrix", "status-strip")
VISIBLE_COMBINE = ("comparison-table", "rounded-formula", "rounding-changes", "verdict")


def _visible(app: Page, ids: tuple[str, ...]) -> dict[str, str]:
    out: dict[str, str] = {}
    for tid in ids:
        el = app.get_by_test_id(tid).first
        expect(el).to_be_visible(timeout=60_000)
        out[tid] = el.inner_text()
    return out


def test_save_restart_reload(app: Page, server: Server) -> None:
    """REQ-14.6-06: save, kill the server, start again, reopen: every number is the same."""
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
    walk_to(app, "single")
    expect(app.get_by_test_id("metric-cards")).to_be_visible(timeout=60_000)
    rev = server.rev()
    _move_threshold(app, 3)
    _wait_revision(app, server, rev + 3)
    expect(app.get_by_test_id("save-indicator")).to_have_text("Saved")
    single = _visible(app, VISIBLE_SINGLE)
    walk_to(app, "combine")
    combine = _visible(app, VISIBLE_COMBINE)
    sid = server.api.get("/api/session").json()["session_id"]
    app.get_by_test_id("btn-save").click()
    expect(app.get_by_test_id("save-indicator")).to_have_text("Saved")

    stop_server(server)  # a kill, not a clean shutdown
    again = start_server(server.home)
    try:
        app.goto(again.url)
        app.wait_for_selector("[data-testid=shell]")
        app.get_by_test_id("brand").click()
        app.get_by_test_id(f"recent-{sid}").click()
        expect(app.get_by_test_id("step-profile")).to_have_attribute("aria-current", "step")
        walk_to(app, "single")
        assert _visible(app, VISIBLE_SINGLE) == single
        walk_to(app, "combine")
        assert _visible(app, VISIBLE_COMBINE) == combine
        shot(app, "M9-T21", "reopened-combine")
    finally:
        stop_server(again)
