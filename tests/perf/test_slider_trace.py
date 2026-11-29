"""M12-T02: slider latency in the browser (REQ-15-01, REQ-14.1-08 traces).

Fifty threshold moves, each an input event on the slider; a MutationObserver stamps when
each of the six linked views last changed (tests/e2e/test_linked_state.py). The 95th
percentile of input -> last DOM update must be <= 100 ms at 10,000 rows (D17 generated
at that size) and <= 300 ms at 100,000 rows (D18, generated on demand). A Playwright
trace of each run is kept in perf-traces/ (the nightly uploads it).
"""

from __future__ import annotations

import math
import statistics
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from ecw.synth.registry import generate
from tests.e2e.conftest import ROOT, Server, walk_to
from tests.e2e.test_linked_state import INSTALL, MOVE

pytestmark = [pytest.mark.perf, pytest.mark.e2e]

TRACES = ROOT / "perf-traces"
MOVES = 50


def _open(app: Page, server: Server, dataset_id: str, n: int) -> None:
    data = generate(dataset_id, n=n).frame.to_csv(index=False).encode("utf-8")
    r = server.api.post(
        "/api/dataset",
        params={"name": f"{dataset_id}_{n}.csv"},
        content=data,
        headers={"content-type": "application/octet-stream"},
        timeout=300,
    )
    assert r.status_code == 200, r.text
    assert r.json()["dataset"]["rows"] == n
    app.reload()
    app.wait_for_selector("[data-testid=shell]")
    app.get_by_test_id("toggle-expert").check()  # free navigation; the views are the same
    walk_to(app, "single")
    expect(app.get_by_test_id("metric-cards")).to_be_visible(timeout=120_000)
    expect(app.get_by_test_id("threshold-line")).to_be_visible(timeout=120_000)
    # the bootstrap arrives last (slow at 100,000 rows) and re-renders the panels: observe
    # only after it, or the observers would watch elements that are gone
    expect(app.get_by_test_id("stability-verdict")).to_be_visible(timeout=300_000)
    app.wait_for_timeout(2000)


@pytest.mark.parametrize(
    ("dataset_id", "n", "budget_ms"), [("D17", 10_000, 100.0), ("D18", 100_000, 300.0)]
)
def test_slider_latency(
    app: Page, server: Server, dataset_id: str, n: int, budget_ms: float
) -> None:
    _open(app, server, dataset_id, n)
    app.evaluate(INSTALL)
    TRACES.mkdir(exist_ok=True)
    trace: Path = TRACES / f"slider-{n}.zip"
    app.context.tracing.start(screenshots=False, snapshots=True)
    lags: list[float] = []
    slow: list[tuple[int, dict[str, int]]] = []
    try:
        for i in range(MOVES):
            key = "ArrowLeft" if i % 4 == 3 else "ArrowRight"  # drift: new thresholds
            changed: dict[str, float] = app.evaluate(MOVE, [key, 1, 1500])
            assert {"line", "roc", "pr", "matrix", "strip"} <= set(changed), (i, changed)
            lags.append(max(changed.values()))
            if lags[-1] > budget_ms:  # name the slow view in the report
                slow.append((i, {k: round(v) for k, v in changed.items()}))
    finally:
        app.context.tracing.stop(path=str(trace))
    lags.sort()
    p95 = lags[math.ceil(0.95 * len(lags)) - 1]  # nearest-rank 95th percentile
    median = statistics.median(lags)
    print(f"slider at {n:,} rows: median {median:.1f} ms, p95 {p95:.1f} ms; trace {trace}")
    assert trace.is_file()
    assert p95 <= budget_ms, (p95, median, slow)
