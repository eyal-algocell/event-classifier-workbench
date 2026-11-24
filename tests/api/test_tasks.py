"""M8-T10: background tasks: bootstrap and rule search (REQ-15-05, REQ-15-04, REQ-9.1-04,
REQ-9.2-01)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from ecw.api.tasks import TaskManager
from ecw.core.bootstrap import curve_cis, fixed_threshold_cis, roc_band
from ecw.core.criteria import CriterionSpec
from ecw.core.direction import resolve_direction
from ecw.core.stability import threshold_stability
from tests.api.helpers import core_dataset, load_synthetic

SEED = 20261120


def _feature(client: TestClient) -> str:
    return str(client.get("/api/ranking").json()["rows"][0]["feature"])


def _wait(client: TestClient, tid: str, timeout: float = 120.0) -> dict[str, Any]:
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        s = client.get(f"/api/tasks/{tid}").json()
        if s["status"] in ("done", "cancelled", "failed"):
            return dict(s)
        time.sleep(0.02)
    raise AssertionError("task did not finish")


def test_uncertainty_b200_equals_core(client: TestClient, home: Path) -> None:
    sid = load_synthetic(client)["session_id"]
    f = _feature(client)
    r = client.post("/api/uncertainty", json={"target": {"feature": f}})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["B"] == 200
    ds, _ = core_dataset(home, sid)
    v = ds.feature(f)
    d = resolve_direction(v.values, v.y)
    thr = client.post("/api/threshold", json={"feature": f}).json()
    from ecw.core.rules import ThresholdRule

    pred = ThresholdRule(d.direction, float(thr["threshold"])).predict(v.values)
    fixed = fixed_threshold_cis(pred, v.y, B=200, seed=SEED)
    assert out["fixed"]["tpr"]["ci"] == list(fixed["tpr"].ci)
    cc = curve_cis(v.values, v.y, d.direction, B=200, seed=SEED, target_fpr=0.1)
    assert out["curve"]["tpr_at_target_fpr"]["ci"] == list(cc["tpr_at_target_fpr"].ci)
    band = roc_band(v.values, v.y, d.direction, B=200, seed=SEED)
    assert out["roc_band"]["lower"] == band.lower.tolist()
    st = threshold_stability(v.values, v.y, d.direction, CriterionSpec("youden"), B=200, seed=SEED)
    assert out["stability"]["verdict"] == st.verdict
    assert out["stability"]["threshold_range"] == list(st.threshold_range)


def test_refine_runs_as_task_with_progress(client: TestClient) -> None:
    load_synthetic(client)
    f = _feature(client)
    r = client.post("/api/uncertainty", json={"target": {"feature": f}, "refine": True})
    assert r.status_code == 202, r.text
    tid = r.json()["task_id"]
    seen = []
    t0 = time.monotonic()
    while time.monotonic() - t0 < 120:
        s = client.get(f"/api/tasks/{tid}").json()
        seen.append(s["progress"])
        if s["status"] == "done":
            break
        time.sleep(0.01)
    assert s["status"] == "done" and s["result"]["B"] == 2000
    assert seen == sorted(seen) and seen[-1] == 1.0 and 0.0 <= seen[0] <= 1.0


def test_cancel_within_500ms(client: TestClient) -> None:
    load_synthetic(client, "D17")
    f = _feature(client)
    tid = client.post("/api/uncertainty", json={"target": {"feature": f}, "refine": True}).json()[
        "task_id"
    ]
    time.sleep(0.2)
    t0 = time.monotonic()
    assert client.delete(f"/api/tasks/{tid}").status_code == 200
    s = _wait(client, tid, timeout=5)
    assert s["status"] == "cancelled"
    assert time.monotonic() - t0 < 0.5


def test_second_task_supersedes_first() -> None:
    import threading

    tm = TaskManager()
    started = threading.Event()

    def slow(cancel: threading.Event, progress: Any) -> dict[str, Any]:
        started.set()
        while not cancel.is_set():
            time.sleep(0.005)
        from ecw.core.bootstrap import Cancelled

        raise Cancelled()

    a = tm.submit("bootstrap", "f1", slow)
    started.wait(5)
    b = tm.submit("bootstrap", "f1", lambda c, p: {"ok": True})
    deadline = time.monotonic() + 5
    while tm.get(b).status != "done" and time.monotonic() < deadline:
        time.sleep(0.01)
    assert tm.get(a).status == "cancelled" and tm.get(b).result == {"ok": True}
    tm.shutdown()


def test_unknown_task_is_404(client: TestClient) -> None:
    assert client.get("/api/tasks/t999").status_code == 404
    assert client.delete("/api/tasks/t999").status_code == 404


def test_failed_task_reports_error() -> None:
    tm = TaskManager()

    def boom(c: Any, p: Any) -> None:
        raise ValueError("bad input")

    tid = tm.submit("x", "y", boom)
    deadline = time.monotonic() + 5
    while tm.get(tid).status not in ("failed",) and time.monotonic() < deadline:
        time.sleep(0.01)
    t = tm.get(tid)
    assert t.status == "failed" and "bad input" in (t.error or "")
    tm.shutdown()


def test_rule_search_task(client: TestClient, home: Path) -> None:
    sid = load_synthetic(client, "D09")["session_id"]
    client.post("/api/split", json={"mode": "stratified", "confirm": True, "revision": 0})
    r = client.post("/api/rule-search", json={"criterion": {"name": "youden"}})
    assert r.status_code == 202
    s = _wait(client, r.json()["task_id"])
    assert s["status"] == "done", s
    res = s["result"]
    assert res["pairs_evaluated"] >= 1 and len(res["candidates"]) >= 1
    assert "rule" in res["candidates"][0]

    from ecw.core.rulesearch import search_pairs
    from ecw.core.split import SplitConfig, SplitMode, split

    ds, _ = core_dataset(home, sid)
    sp = split(SplitConfig(SplitMode.STRATIFIED, 60, 20, 20, SEED), ds.y)
    tr, va = sp.mask(0), sp.mask(1)
    core = search_pairs(
        ds.X[tr], ds.y[tr], ds.X[va], ds.y[va], list(ds.features), CriterionSpec("youden")
    )
    assert res["candidates"][0]["rule"] == core.candidates[0].rule.text()
    from tests.api.helpers import same

    assert same(res["candidates"][0]["validation"], core.candidates[0].validation)
    assert same(res["candidates"][0]["train"], core.candidates[0].train)


@pytest.mark.parametrize("refine", [False, True])
def test_uncertainty_unknown_feature(client: TestClient, refine: bool) -> None:
    load_synthetic(client)
    r = client.post("/api/uncertainty", json={"target": {"feature": "nope"}, "refine": refine})
    assert r.status_code == 404


def test_uncertainty_names_its_threshold(client: TestClient) -> None:
    """M9-T25 (REQ-10.4-01): fixed-threshold intervals say which threshold they are for, so
    the cards never pair a new value with the previous threshold's interval."""
    load_synthetic(client, "D02")
    f = _feature(client)
    t = client.get("/api/threshold", params={"feature": f}).json()
    r = client.post("/api/uncertainty", json={"target": {"feature": f}}).json()
    assert r["threshold"] == t["threshold"]
