"""M8-T17: sessions API (REQ-10.2-01, REQ-10.1-01)."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from tests.api.helpers import load_synthetic


def test_list_recent_sessions_excludes_sandbox(client: TestClient, home: Path) -> None:
    a = load_synthetic(client, "D02")["session_id"]
    b = load_synthetic(client, "D07")["session_id"]
    p = home / "sessions" / a / "session.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    d["sandbox"] = True
    p.write_text(json.dumps(d), encoding="utf-8")
    ids = [s["id"] for s in client.get("/api/sessions").json()["sessions"]]
    assert ids == [b]


def test_open_switches_active_session(client: TestClient) -> None:
    a = load_synthetic(client, "D02")["session_id"]
    load_synthetic(client, "D07")
    r = client.post(f"/api/sessions/{a}/open")
    assert r.status_code == 200 and r.json()["session_id"] == a
    assert client.get("/api/session").json()["session_id"] == a


def test_open_unknown_session(client: TestClient) -> None:
    r = client.post("/api/sessions/deadbeef0000/open")
    assert r.status_code == 404


def test_force_save_returns_path(client: TestClient, home: Path) -> None:
    sid = load_synthetic(client)["session_id"]
    r = client.post("/api/session/save").json()
    assert Path(r["path"]) == home / "sessions" / sid / "session.json"
    assert Path(r["path"]).is_file()


def test_undo_redo(client: TestClient) -> None:
    load_synthetic(client)
    f = client.get("/api/ranking").json()["rows"][0]["feature"]
    client.post(
        "/api/threshold",
        json={"feature": f, "criterion": "manual", "index": 3, "commit": True, "revision": 0},
    )
    u = client.post("/api/session/undo", json={"revision": 1}).json()
    assert u["can_undo"] is False and u["can_redo"] is True and u["revision"] == 2
    assert client.get("/api/threshold", params={"feature": f}).json()["criterion"] == "youden"
    r = client.post("/api/session/redo", json={"revision": 2}).json()
    assert r["can_redo"] is False and r["can_undo"] is True
    assert client.get("/api/threshold", params={"feature": f}).json()["index"] == 3


def test_undo_nothing_and_stale(client: TestClient) -> None:
    load_synthetic(client)
    assert client.post("/api/session/undo", json={"revision": 0}).status_code == 409
    assert client.post("/api/session/undo", json={"revision": 7}).status_code == 409


def test_session_summary_fields(client: TestClient) -> None:
    load_synthetic(client)
    s = client.get("/api/session").json()
    assert {"dataset_name", "rows", "split_version", "seed", "mode", "revision"} <= set(s)


def test_put_mode(client: TestClient) -> None:
    """M9-T20 (REQ-2-01): the expert toggle persists in the session, outside undo."""
    load_synthetic(client, "D02")
    before = client.get("/api/session").json()
    r = client.put("/api/session/mode", json={"mode": "expert"})
    assert r.status_code == 200, r.text
    assert r.json()["mode"] == "expert"
    after = client.get("/api/session").json()
    assert after["revision"] == before["revision"]
    assert after["can_undo"] == before["can_undo"]
    assert client.put("/api/session/mode", json={"mode": "novice"}).status_code == 422


def test_acknowledge_warning_is_logged(client: TestClient) -> None:
    """M9-T20 (REQ-2-08): acknowledgements go to the log, which undo never touches."""
    load_synthetic(client, "D02")
    s = client.get("/api/session").json()
    assert s["acknowledged"] == []
    body = {"key": "in_sample", "about": "f_d30, threshold", "step": "single"}
    body["revision"] = s["revision"]
    r = client.post("/api/warnings/ack", json=body)
    assert r.status_code == 200, r.text
    s2 = client.get("/api/session").json()
    assert [(w["key"], w["about"], w["step"]) for w in s2["acknowledged"]] == [
        ("in_sample", "f_d30, threshold", "single")
    ]
    assert s2["config"] == s["config"]
    assert s2["has_mapping"] is True and s2["n_models"] == 0
    again = client.post("/api/warnings/ack", json={**body, "revision": s2["revision"]})
    assert again.status_code == 200
    assert len(client.get("/api/session").json()["acknowledged"]) == 1  # idempotent
    stale = client.post("/api/warnings/ack", json={**body, "key": "x", "revision": 0})
    assert stale.status_code == 409
