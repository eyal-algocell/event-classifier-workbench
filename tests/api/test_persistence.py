"""M8-T13: autosave and reload (REQ-15-13, REQ-14.6-06 server half)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from ecw.api import session as session_mod
from ecw.api.app import create_app
from ecw.api.autosave import Autosaver
from tests.api.conftest import BASE
from tests.api.helpers import load_synthetic


def _rev(c: TestClient) -> int:
    return int(c.get("/api/session").json()["revision"])


def _session_file(home: Path, sid: str) -> Path:
    return home / "sessions" / sid / "session.json"


def test_every_commit_writes_the_session_file(client: TestClient, home: Path) -> None:
    sid = load_synthetic(client)["session_id"]
    p = _session_file(home, sid)
    before = p.read_text(encoding="utf-8")
    f = client.get("/api/ranking").json()["rows"][0]["feature"]
    client.post(
        "/api/threshold",
        json={"feature": f, "criterion": "manual", "index": 3, "commit": True, "revision": 0},
    )
    after = json.loads(p.read_text(encoding="utf-8"))
    assert p.read_text(encoding="utf-8") != before
    assert after["config"]["features"][f]["index"] == 3 and after["revision"] == 1


class FakeClock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def test_timer_saves_dirty_sessions_every_30s(client: TestClient, home: Path) -> None:
    sid = load_synthetic(client)["session_id"]
    ws = client.app.state.workspace  # type: ignore[attr-defined]
    clock = FakeClock()
    saver = Autosaver(ws, clock=clock, interval=30.0)
    writes: list[int] = []
    real = ws.persist

    def spy(a: Any) -> None:
        writes.append(1)
        real(a)

    ws.persist = spy  # type: ignore[method-assign]
    ws.dirty = True
    clock.t += 29
    saver.tick()
    assert writes == []
    clock.t += 1
    saver.tick()
    assert writes == [1] and ws.dirty is False
    clock.t += 30
    saver.tick()  # nothing changed since: no write
    assert writes == [1]
    assert _session_file(home, sid).exists()


def _build_analysis(c: TestClient) -> dict[str, Any]:
    sid = load_synthetic(c, "D17")["session_id"]
    feats = [r["feature"] for r in c.get("/api/ranking").json()["rows"]]
    c.post(
        "/api/threshold",
        json={"feature": feats[0], "criterion": "youden", "commit": True, "revision": _rev(c)},
    )
    c.post("/api/split", json={"mode": "stratified", "confirm": True, "revision": _rev(c)})
    c.post(
        "/api/model/fit",
        json={
            "family": "logistic",
            "features": feats[:3],
            "settings": {"C": 1.0},
            "revision": _rev(c),
        },
    )
    c.post(
        "/api/model/evaluate",
        json={"config_name": "lr3", "target": {"model": "m1"}, "revision": _rev(c)},
    )
    return {"sid": sid, "feature": feats[0]}


def _snapshot(c: TestClient, feature: str) -> dict[str, Any]:
    return {
        "threshold": c.get("/api/threshold", params={"feature": feature}).json(),
        "ranking": c.get("/api/ranking").json(),
        "models": c.get("/api/models").json(),
        "export": c.get("/api/model/m1/export").json(),
        "log": c.get("/api/test-log").json(),
        "session": c.get("/api/session").json(),
    }


def test_reload_in_fresh_app_gives_identical_json(home: Path) -> None:
    with TestClient(create_app(), base_url=BASE, client=("127.0.0.1", 1)) as c1:
        info = _build_analysis(c1)
        first = _snapshot(c1, info["feature"])
    with TestClient(create_app(), base_url=BASE, client=("127.0.0.1", 1)) as c2:
        r = c2.post(f"/api/sessions/{info['sid']}/open")
        assert r.status_code == 200, r.text
        second = _snapshot(c2, info["feature"])
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


def test_save_failure_keeps_change_and_warns(
    client: TestClient, home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    load_synthetic(client)
    f = client.get("/api/ranking").json()["rows"][0]["feature"]

    def read_only(path: Path, data: bytes) -> None:
        raise PermissionError(13, "Access is denied", str(path))

    monkeypatch.setattr(session_mod, "atomic_write", read_only)
    r = client.post(
        "/api/threshold",
        json={"feature": f, "criterion": "manual", "index": 4, "commit": True, "revision": 0},
    )
    assert r.status_code == 200
    w = r.json()["save_failed"]
    assert w["code"] == "save_failed" and w["action"]
    assert client.get("/api/threshold", params={"feature": f}).json()["index"] == 4


def test_truncated_session_falls_back_to_backup(home: Path) -> None:
    with TestClient(create_app(), base_url=BASE, client=("127.0.0.1", 1)) as c1:
        sid = load_synthetic(c1)["session_id"]
        f = c1.get("/api/ranking").json()["rows"][0]["feature"]
        c1.post(
            "/api/threshold",
            json={"feature": f, "criterion": "manual", "index": 2, "commit": True, "revision": 0},
        )
        c1.post(
            "/api/threshold",
            json={"feature": f, "criterion": "manual", "index": 6, "commit": True, "revision": 1},
        )
    p = _session_file(home, sid)
    p.write_bytes(p.read_bytes()[:40])  # truncated mid-write
    with TestClient(create_app(), base_url=BASE, client=("127.0.0.1", 1)) as c2:
        r = c2.post(f"/api/sessions/{sid}/open")
        assert r.status_code == 200, r.text
        assert "backup" in r.json()["notice"]
        assert c2.get("/api/threshold", params={"feature": f}).json()["index"] == 2
