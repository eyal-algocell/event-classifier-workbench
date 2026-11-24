"""M9-T09: distribution panel with draggable threshold (REQ-5.4-01, REQ-5.4-06, REQ-5.1-10)."""

from __future__ import annotations

import base64
import math
import struct
from typing import Any

from playwright.sync_api import Page, expect

from tests.e2e.conftest import Server, api_threshold, open_single, shot

BAND_NOTE = (
    "A band has two parameters and overfits more easily than a single threshold. "
    "Confirm it on validation data."
)


def unpack(v: Any) -> list[float]:
    if isinstance(v, dict):
        raw = base64.b64decode(v["b64"])
        fmt = "<%dd" if v["dtype"] == "float64" else "<%dq"
        return list(struct.unpack(fmt % (len(raw) // 8), raw))
    return [math.inf if x == "inf" else -math.inf if x == "-inf" else x for x in v]


def grid(server: Server, feature: str) -> list[float]:
    roc = server.api.post("/api/roc", json={"feature": feature}).json()
    return unpack(roc["grid"]["thresholds"])


def step(th: list[float], index: int, k: int) -> int:
    order = sorted(range(len(th)), key=lambda i: th[i])
    pos = order.index(index)
    return order[max(0, min(len(order) - 1, pos + k))]


def test_shared_bins_and_regions(app: Page, server: Server) -> None:
    f = open_single(app, server)
    d = server.api.post("/api/distribution", json={"feature": f}).json()
    panel = app.get_by_test_id("distribution-panel")
    n = len(d["edges"]) - 1
    expect(panel.get_by_test_id("bars-true").locator("rect")).to_have_count(n)
    expect(panel.get_by_test_id("bars-false").locator("rect")).to_have_count(n)
    expect(panel.get_by_test_id("called-true-region")).to_be_visible()
    legend = panel.get_by_test_id("region-legend")
    for term in ("TP", "FP", "FN", "TN", "Called true", "Called false"):
        expect(legend).to_contain_text(term)
    shot(app, "M9-T09", "distribution-d02")


def test_line_is_a_slider_with_rule_text(app: Page, server: Server) -> None:
    f = open_single(app, server)
    t = api_threshold(server, f)
    line = app.get_by_test_id("threshold-line")
    expect(line).to_have_attribute("role", "slider")
    expect(line).to_have_attribute("aria-valuetext", t["rule"])


def test_drag_changes_status_strip(app: Page, server: Server) -> None:
    f = open_single(app, server)
    rule = app.get_by_test_id("status-rule")
    before = rule.inner_text()
    box = app.get_by_test_id("drag-surface").bounding_box()
    assert box
    y = box["y"] + box["height"] / 2
    app.mouse.move(box["x"] + box["width"] * 0.5, y)
    app.mouse.down()
    for frac in (0.55, 0.65, 0.75, 0.8):
        app.mouse.move(box["x"] + box["width"] * frac, y)
    app.mouse.up()
    expect(rule).not_to_have_text(before)
    committed = _wait_manual(server, f)
    expect(rule).to_have_text(committed["rule"])
    expect(app.get_by_test_id("btn-undo")).to_be_enabled()


def test_arrow_keys_move_one_and_ten_grid_steps(app: Page, server: Server) -> None:
    f = open_single(app, server)
    th = grid(server, f)
    start = api_threshold(server, f)["index"]
    line = app.get_by_test_id("threshold-line")
    line.focus()
    app.keyboard.press("ArrowRight")
    one = step(th, start, 1)
    _wait_index(server, f, one)
    _wait_shown(app, server, f)  # keys move from the threshold on screen: let it arrive
    app.keyboard.press("Shift+ArrowRight")
    _wait_index(server, f, step(th, one, 10))
    _wait_shown(app, server, f)
    app.keyboard.press("ArrowLeft")
    _wait_index(server, f, step(th, step(th, one, 10), -1))


def _wait_shown(app: Page, server: Server, feature: str) -> None:
    """The page shows the committed threshold (the next key press moves from it)."""
    rule = api_threshold(server, feature)["rule"]
    expect(app.get_by_test_id("threshold-line")).to_have_attribute("aria-valuetext", rule)


def _wait_manual(server: Server, feature: str, tries: int = 50) -> dict[str, Any]:
    import time

    for _ in range(tries):
        t = api_threshold(server, feature)
        if t["criterion"] == "manual":
            return t
        time.sleep(0.1)
    raise AssertionError("the drag was not committed")


def _wait_index(server: Server, feature: str, want: int, tries: int = 50) -> None:
    import time

    for _ in range(tries):
        t = api_threshold(server, feature)
        if t["criterion"] == "manual" and t["index"] == want:
            return
        time.sleep(0.1)
    raise AssertionError(f"index {api_threshold(server, feature)['index']} != {want}")


def test_band_form_two_lines_and_note(app: Page, server: Server) -> None:
    open_single(app, server)
    app.get_by_test_id("form-band").check()
    expect(app.get_by_test_id("band-note")).to_have_text(BAND_NOTE)
    expect(app.get_by_test_id("band-a")).to_be_visible()
    expect(app.get_by_test_id("band-b")).to_be_visible()
    a = float(app.get_by_test_id("band-a").get_attribute("aria-valuenow") or "nan")
    b = float(app.get_by_test_id("band-b").get_attribute("aria-valuenow") or "nan")
    assert a <= b
    app.get_by_test_id("band-a").focus()
    for _ in range(30):
        app.keyboard.press("Shift+ArrowRight")  # push a past b: edges stay ordered
    app.wait_for_timeout(1500)
    a2 = float(app.get_by_test_id("band-a").get_attribute("aria-valuenow") or "nan")
    b2 = float(app.get_by_test_id("band-b").get_attribute("aria-valuenow") or "nan")
    assert a2 <= b2
    shot(app, "M9-T09", "distribution-band")


def test_no_stale_banner_after_band_moves(app: Page, server: Server) -> None:
    open_single(app, server)
    app.get_by_test_id("form-band").check()
    app.get_by_test_id("band-b").focus()
    for _ in range(5):
        app.keyboard.press("ArrowRight")
    app.wait_for_timeout(1000)
    expect(app.get_by_test_id("banner")).to_have_count(0)
    height = app.evaluate("document.querySelector('.canvas').scrollHeight")
    assert height < 4000, height
