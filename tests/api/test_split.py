"""M8-T08: split endpoint (REQ-3-13 POST /split, REQ-7.2-01)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from ecw.core.split import SplitConfig, SplitMode, part_histograms, part_summary, split
from ecw.core.split_checks import run_checks
from tests.api.helpers import core_dataset, load_synthetic, same


def _feature(client: TestClient) -> str:
    return str(client.get("/api/ranking").json()["rows"][0]["feature"])


def test_preview_equals_core_and_changes_nothing(client: TestClient, home: Path) -> None:
    sid = load_synthetic(client)["session_id"]
    f = _feature(client)
    body = {
        "mode": "stratified",
        "proportions": [60, 20, 20],
        "seed": 7,
        "feature": f,
        "preview": True,
    }
    r = client.post("/api/split", json=body)
    assert r.status_code == 200, r.text
    out = r.json()
    ds, _ = core_dataset(home, sid)
    res = split(SplitConfig(SplitMode.STRATIFIED, 60, 20, 20, 7), ds.y)
    assert same(out["parts"], part_summary(res, ds.y))
    assert same(out["histograms"], part_histograms(res, ds.X[:, ds.features.index(f)], ds.y))
    assert same(out["checks"], run_checks(res.assignment, ds.y, ds.X, list(ds.features)))
    s = client.get("/api/session").json()
    assert s["split_version"] is None and s["revision"] == 0


def test_dividers_snap_to_five_percent(client: TestClient) -> None:
    load_synthetic(client)
    out = client.post(
        "/api/split", json={"mode": "random", "dividers": [0.62, 0.81], "preview": True}
    ).json()
    assert out["config"]["train"] == 60 and out["config"]["validation"] == 20


def test_confirm_commits_and_returns_version(client: TestClient) -> None:
    load_synthetic(client)
    r = client.post(
        "/api/split",
        json={"mode": "stratified", "proportions": [60, 20, 20], "confirm": True, "revision": 0},
    )
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 1
    s = client.get("/api/session").json()
    assert s["split_version"] == 1 and s["can_undo"]
    roc = client.post("/api/roc", json={"feature": _feature(client)}).json()
    assert roc["part"] == "Train"
    val = client.post("/api/roc", json={"feature": _feature(client), "part": "validation"})
    assert val.json()["part"] == "Validation"


def test_reconfirm_without_evaluation_replaces(client: TestClient) -> None:
    load_synthetic(client)
    client.post(
        "/api/split",
        json={"mode": "random", "proportions": [60, 20, 20], "confirm": True, "revision": 0},
    )
    rev = client.get("/api/session").json()["revision"]
    r = client.post(
        "/api/split",
        json={"mode": "random", "proportions": [70, 15, 15], "confirm": True, "revision": rev},
    ).json()
    assert r["version"] == 2
    assert [v["number"] for v in r["versions"]] == [2]  # v1 had no test use: replaced


def test_after_test_evaluation_new_version_and_log_kept(client: TestClient) -> None:
    load_synthetic(client)
    client.post(
        "/api/split",
        json={"mode": "random", "proportions": [60, 20, 20], "confirm": True, "revision": 0},
    )
    a = client.app.state.workspace.active  # type: ignore[attr-defined]
    a.state.append_log(
        "test_evaluations",
        {"n": 1, "config_name": "x", "split_version": 1},
        revision=a.state.revision,
    )
    rev = a.state.revision
    r = client.post(
        "/api/split",
        json={"mode": "random", "proportions": [70, 15, 15], "confirm": True, "revision": rev},
    ).json()
    assert r["version"] == 2
    assert [v["number"] for v in r["versions"]] == [1, 2]
    assert a.state.log["test_evaluations"][0]["split_version"] == 1


def test_undo_moves_active_version_but_keeps_versions(client: TestClient) -> None:
    load_synthetic(client)
    client.post(
        "/api/split",
        json={"mode": "random", "proportions": [60, 20, 20], "confirm": True, "revision": 0},
    )
    a = client.app.state.workspace.active  # type: ignore[attr-defined]
    a.state.undo(revision=a.state.revision)
    assert client.get("/api/session").json()["split_version"] is None
    assert len(a.state.log["split_versions"]) == 1


def test_grouped_without_group_column(client: TestClient) -> None:
    load_synthetic(client)
    r = client.post("/api/split", json={"mode": "grouped", "preview": True})
    assert r.status_code == 422
    err = r.json()["error"]
    assert "group column" in err["message"] and err["action"]


def test_grouped_with_group_column(client: TestClient, home: Path) -> None:
    rng = np.random.default_rng(0)
    lines = ["label,x,drive"] + [
        f"{int(rng.random() < 0.4)},{rng.normal():.4f},d{i // 10}" for i in range(400)
    ]
    up = client.post(
        "/api/dataset",
        params={"name": "g.csv"},
        content="\n".join(lines).encode(),
        headers={"content-type": "application/octet-stream"},
    ).json()
    m = up["mapping"]
    m["roles"]["drive"] = "group"
    client.put("/api/mapping", json={"revision": 0, "mapping": m})
    out = client.post("/api/split", json={"mode": "grouped", "preview": True}).json()
    leak = next(c for c in out["checks"] if c["key"] == "group_leakage")
    assert leak["status"] == "pass"


def test_v2_modes_refused(client: TestClient) -> None:
    load_synthetic(client)
    r = client.post("/api/split", json={"mode": "time_ordered", "preview": True})
    assert r.status_code == 422
    assert r.json()["error"]["message"] == "Time-ordered split is not available in this version."


def test_bad_shares(client: TestClient) -> None:
    load_synthetic(client)
    r = client.post(
        "/api/split", json={"mode": "random", "proportions": [50, 20, 20], "preview": True}
    )
    assert r.status_code == 422
    assert "add up to 100" in r.json()["error"]["message"]


def test_confirm_needs_revision(client: TestClient) -> None:
    load_synthetic(client)
    r = client.post("/api/split", json={"mode": "random", "confirm": True, "revision": 9})
    assert r.status_code == 409
