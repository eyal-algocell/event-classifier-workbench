"""M9-T25: linked-state latency (REQ-5-01, REQ-5.4-08, REQ-10.4-01, REQ-10.4-02,
REQ-14.6-03, REQ-15-01 at 10,000 rows).

Six views follow one threshold state: the distribution line, the ROC point, the PR point,
the confusion matrix, the metric cards and the status strip. A MutationObserver stamps
when each last changed after a programmatic slider move; the values are then compared
with the API's answer for that threshold. Models do not drive these six views in M9 (the
Combine screen has its own model views), so "changing the model" is not exercised here.
"""

from __future__ import annotations

import statistics
import time
from typing import Any

from playwright.sync_api import Page, expect

from ecw.core.format import format_count, format_rate
from ecw.synth.registry import generate
from tests.e2e.conftest import Server, shot, walk_to

VIEWS = """{
  line: '[data-testid=threshold-line]',
  roc: '[data-testid=roc-panel] [data-testid=op-point]',
  pr: '[data-testid=pr-panel] [data-testid=op-point]',
  matrix: '[data-testid=confusion-matrix]',
  cards: '[data-testid=metric-cards]',
  strip: '[data-testid=status-strip]',
}"""

INSTALL = (
    """() => {
  const views = """
    + VIEWS
    + """;
  if (window.__lc) window.__lc.observers.forEach((o) => o.disconnect());
  const lc = {last: {}, observers: []};
  for (const [name, sel] of Object.entries(views)) {
    const el = document.querySelector(sel);
    const root = name === 'roc' || name === 'pr' ? el.parentElement : el;
    // bootstrap intervals (F1, MCC) are slower work that arrives later with inline progress
    const o = new MutationObserver((records) => {
      const own = records.some((r) => {
        const n = r.target.nodeType === 1 ? r.target : r.target.parentElement;
        return !(n && n.closest('[data-source=bootstrap]'));
      });
      if (own) lc.last[name] = performance.now();
    });
    o.observe(root, {subtree: true, childList: true, attributes: true, characterData: true});
    lc.observers.push(o);
  }
  window.__lc = lc;
}"""
)

MOVE = """async ([key, times, settle]) => {
  const el = document.querySelector('[data-testid=threshold-line]');
  el.focus();
  window.__lc.last = {};
  const t0 = performance.now();
  for (let i = 0; i < times; i++) {
    el.dispatchEvent(new KeyboardEvent('keydown', {key, bubbles: true}));
  }
  el.dispatchEvent(new KeyboardEvent('keyup', {key, bubbles: true}));
  await new Promise((r) => setTimeout(r, settle));
  const out = {};
  for (const [k, v] of Object.entries(window.__lc.last)) out[k] = v - t0;
  return out;
}"""


def _padded_d17(app: Page, server: Server) -> str:
    frame = generate("D17", n=10_000).frame
    data = frame.to_csv(index=False).encode("utf-8")
    r = server.api.post(
        "/api/dataset",
        params={"name": "D17_10k.csv"},
        content=data,
        headers={"content-type": "application/octet-stream"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["dataset"]["rows"] == 10_000
    app.reload()
    app.wait_for_selector("[data-testid=shell]")
    app.get_by_test_id("toggle-expert").check()  # free navigation; the views are the same
    walk_to(app, "single")
    expect(app.get_by_test_id("metric-cards")).to_be_visible(timeout=60_000)
    app.wait_for_timeout(1500)  # let the first load (ranking, curves, bootstrap) settle
    return app.locator("#single-title").inner_text().split(": ", 1)[1]


def _committed(server: Server, feature: str, revision: int) -> dict[str, Any]:
    deadline = time.monotonic() + 15
    while server.rev() < revision:
        assert time.monotonic() < deadline, f"revision stayed at {server.rev()}, wanted {revision}"
        time.sleep(0.05)
    t: dict[str, Any] = server.api.get("/api/threshold", params={"feature": feature}).json()
    return t


def _assert_views_show(app: Page, t: dict[str, Any]) -> None:
    m = {c["key"]: c["value"] for c in t["metrics"]}
    c = t["confusion"]["counts"]
    expect(app.get_by_test_id("status-rule")).to_have_text(t["rule"])
    expect(app.get_by_test_id("threshold-line")).to_have_attribute("aria-valuetext", t["rule"])
    for k in ("tp", "fp", "fn", "tn"):
        expect(app.get_by_test_id(f"cm-{k}").locator(".cm-count")).to_have_text(format_count(c[k]))
    for k in ("tpr", "fpr", "precision"):
        expect(app.get_by_test_id(f"card-{k}-value")).to_have_text(format_rate(m[k], "expert"))
    roc = app.get_by_test_id("roc-panel").get_by_test_id("op-point")
    pr = app.get_by_test_id("pr-panel").get_by_test_id("op-point")
    assert abs(float(roc.get_attribute("data-x") or "nan") - m["fpr"]) < 1e-9
    assert abs(float(roc.get_attribute("data-y") or "nan") - m["tpr"]) < 1e-9
    assert abs(float(pr.get_attribute("data-x") or "nan") - m["tpr"]) < 1e-9
    assert abs(float(pr.get_attribute("data-y") or "nan") - m["precision"]) < 1e-9


def test_all_views_update_within_100ms(app: Page, server: Server) -> None:
    """REQ-14.6-03 / REQ-15-01: median over 30 moves of the last view change <= 100 ms."""
    f = _padded_d17(app, server)
    app.evaluate(INSTALL)
    lags: list[float] = []
    for i in range(30):
        rev = server.rev()
        key = "ArrowRight" if i % 2 == 0 else "ArrowLeft"
        if i % 6 >= 3:
            key = "ArrowRight"  # drift right so successive moves land on new thresholds
        # 1.5 s window: anything late (a stale or slow view) is caught, not missed
        changed: dict[str, float] = app.evaluate(MOVE, [key, 1, 1500])
        # cards may keep the same rounded values for a one-step move; the rest always move
        assert {"line", "roc", "pr", "matrix", "strip"} <= set(changed), (i, changed)
        lags.append(max(changed.values()))
        if i % 10 == 0:
            _assert_views_show(app, _committed(server, f, rev + 1))
    lags.sort()
    median = statistics.median(lags)
    p95 = lags[int(0.95 * (len(lags) - 1))]
    print(f"linked-state lag at 10,000 rows: median {median:.1f} ms, p95 {p95:.1f} ms")
    assert median <= 100, (median, p95, lags)


def test_no_stale_view(app: Page, server: Server) -> None:
    """REQ-10.4-01 / REQ-5.4-08: after a 50-move burst every view shows the final threshold;
    a feature change and a split also move all six views together."""
    f = _padded_d17(app, server)
    app.evaluate(INSTALL)
    rev = server.rev()
    app.evaluate(MOVE, ["ArrowRight", 50, 1500])
    t = _committed(server, f, rev + 1)
    _assert_views_show(app, t)
    shot(app, "M9-T25", "after-burst")

    # another feature: every view follows
    rows = app.get_by_test_id("ranking-table").locator("tbody tr")
    other = rows.nth(1).locator("td").first.inner_text().split(" — ")[0]
    rows.nth(1).click()
    expect(app.locator("#single-title")).to_have_text(f"Single feature: {other}")
    expect(app.get_by_test_id("status-feature")).to_have_text(other, timeout=30_000)
    app.wait_for_timeout(1000)
    t2 = server.api.get("/api/threshold", params={"feature": other}).json()
    _assert_views_show(app, t2)

    # a confirmed split: the part becomes Train and every view shows Train counts
    server.api.post(
        "/api/split", json={"mode": "stratified", "confirm": True, "revision": server.rev()}
    ).raise_for_status()
    app.reload()
    app.wait_for_selector("[data-testid=shell]")
    expect(app.get_by_test_id("status-part")).to_have_text("Train", timeout=60_000)
    feature = app.locator("#single-title").inner_text().split(": ", 1)[1]
    app.wait_for_timeout(1000)
    t3 = server.api.get("/api/threshold", params={"feature": feature}).json()
    assert t3["part"] == "Train"
    _assert_views_show(app, t3)
