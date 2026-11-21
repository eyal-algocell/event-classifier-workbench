"""Regression tests for the M8 independent review findings."""

from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from ecw.api.state import SessionState, StaleRevision
from tests.api.helpers import load_synthetic


def _rev(c: TestClient) -> int:
    return int(c.get("/api/session").json()["revision"])


def _feature(c: TestClient) -> str:
    return str(c.get("/api/ranking").json()["rows"][0]["feature"])


def _confirm(c: TestClient, shares: list[int]) -> dict[str, Any]:
    r = c.post(
        "/api/split",
        json={"mode": "stratified", "proportions": shares, "confirm": True, "revision": _rev(c)},
    )
    assert r.status_code == 200, r.text
    return dict(r.json())


# --- C1: no Test rows through part="all" or the ranking once a split exists -------------


def test_part_all_is_locked_after_split(client: TestClient) -> None:
    load_synthetic(client)
    f = _feature(client)
    assert client.post("/api/roc", json={"feature": f, "part": "all"}).status_code == 200
    _confirm(client, [60, 20, 20])
    r = client.post("/api/roc", json={"feature": f, "part": "all"})
    assert r.status_code == 423 and r.json()["error"]["code"] == "test_locked"


def test_ranking_uses_train_rows_after_split(client: TestClient) -> None:
    load_synthetic(client)
    before = client.get("/api/ranking").json()
    assert before["part"] == "all data"
    _confirm(client, [60, 20, 20])
    after = client.get("/api/ranking").json()
    assert after["part"] == "Train"
    f = after["rows"][0]["feature"]
    roc = client.post("/api/roc", json={"feature": f}).json()
    assert after["rows"][0]["auc_corrected"] == pytest.approx(roc["auc"], abs=1e-12)


# --- C2: the sheet route cannot reset a session ------------------------------------------


def test_sheet_choice_only_when_asked(client: TestClient) -> None:
    load_synthetic(client)
    f = _feature(client)
    client.post(
        "/api/threshold", json={"feature": f, "criterion": "youden", "commit": True, "revision": 0}
    )
    r = client.post("/api/dataset/sheet", json={"sheet": "anything"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_sheet_choice"
    assert _rev(client) == 1 and client.get("/api/session").json()["can_undo"]


# --- C3: part-derived results follow the split and the seed ------------------------------


def test_roc_and_threshold_follow_resplit(client: TestClient) -> None:
    load_synthetic(client)
    f = _feature(client)
    _confirm(client, [60, 20, 20])
    n60 = client.post("/api/roc", json={"feature": f}).json()["n"]
    t60 = client.post("/api/threshold", json={"feature": f}).json()["confusion"]["counts"]
    _confirm(client, [40, 30, 30])
    n40 = client.post("/api/roc", json={"feature": f}).json()["n"]
    t40 = client.post("/api/threshold", json={"feature": f}).json()["confusion"]["counts"]
    assert n40 < n60
    assert sum(t40.values()) == n40 and sum(t60.values()) == n60


def test_roc_follows_seed(client: TestClient) -> None:
    load_synthetic(client)
    f = _feature(client)
    _confirm(client, [60, 20, 20])
    a = client.post("/api/roc", json={"feature": f}).json()["auc"]
    client.put("/api/seed", json={"seed": 999, "revision": _rev(client)})
    _confirm(client, [60, 20, 20])
    b = client.post("/api/roc", json={"feature": f}).json()["auc"]
    assert a != b


# --- C4: undo after a replacing confirm ---------------------------------------------------


def test_undo_after_replaced_split_via_api(client: TestClient) -> None:
    load_synthetic(client)
    f = _feature(client)
    _confirm(client, [60, 20, 20])
    _confirm(client, [70, 15, 15])  # replaces v1 (no test use)
    u = client.post("/api/session/undo", json={"revision": _rev(client)})
    assert u.status_code == 200 and u.json()["split_version"] == 1
    roc = client.post("/api/roc", json={"feature": f})
    assert roc.status_code == 200, roc.text
    assert client.get("/api/models").status_code == 200


def test_new_version_after_real_evaluation(client: TestClient) -> None:
    load_synthetic(client)
    f = _feature(client)
    _confirm(client, [60, 20, 20])
    client.post(
        "/api/threshold",
        json={"feature": f, "criterion": "youden", "commit": True, "revision": _rev(client)},
    )
    ev = client.post(
        "/api/model/evaluate",
        json={"config_name": "t", "target": {"feature": f}, "revision": _rev(client)},
    )
    assert ev.status_code == 200
    out = _confirm(client, [70, 15, 15])
    assert [v["number"] for v in out["versions"]] == [1, 2]
    assert client.get("/api/test-log").json()["entries"][0]["split_version"] == 1


# --- I1: the revision guard is atomic -------------------------------------------------------


def test_concurrent_commits_at_one_revision_only_one_wins() -> None:
    old = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    try:
        for _ in range(20):
            s = SessionState()
            wins: list[int] = []
            barrier = threading.Barrier(8)

            def go(
                i: int,
                s: SessionState = s,
                wins: list[int] = wins,
                barrier: threading.Barrier = barrier,
            ) -> None:
                barrier.wait()
                try:
                    s.commit({"target_fpr": 0.01 * (i + 1)}, revision=0)
                    wins.append(i)
                except StaleRevision:
                    pass

            ts = [threading.Thread(target=go, args=(i,)) for i in range(8)]
            for t in ts:
                t.start()
            for t in ts:
                t.join()
            assert len(wins) == 1 and s.revision == 1
    finally:
        sys.setswitchinterval(old)


# --- I2: Origin must be the server's own origin --------------------------------------------


@pytest.mark.parametrize(
    "origin", ["http://localhost:3000", "http://127.0.0.1:9999", "http://localhost:8765"]
)
def test_other_local_origins_rejected(client: TestClient, origin: str) -> None:
    r = client.post("/api/dataset/synthetic", json={"id": "D02"}, headers={"origin": origin})
    assert r.status_code == 403


def test_same_origin_accepted(client: TestClient) -> None:
    r = client.post(
        "/api/dataset/synthetic", json={"id": "D02"}, headers={"origin": "http://127.0.0.1:8765"}
    )
    assert r.status_code == 200


def test_upload_requires_octet_stream(client: TestClient) -> None:
    r = client.post(
        "/api/dataset",
        params={"name": "a.csv"},
        content=b"label,x\n1,2\n",
        headers={"content-type": "text/plain"},
    )
    assert r.status_code == 415


# --- I3: Test rows need the same seed and data, not only the same model ------------------


def test_errors_test_part_relocks_after_seed_change(client: TestClient) -> None:
    load_synthetic(client, "D07")
    _confirm(client, [60, 20, 20])
    feats = [r["feature"] for r in client.get("/api/ranking").json()["rows"]]
    client.post(
        "/api/model/fit",
        json={
            "family": "logistic",
            "features": feats[:2],
            "settings": {"C": 1.0},
            "revision": _rev(client),
        },
    )
    client.post(
        "/api/model/evaluate",
        json={"config_name": "lr", "target": {"model": "m1"}, "revision": _rev(client)},
    )
    q = {"target": "model:m1", "part": "test", "tab": "all"}
    assert client.get("/api/errors", params=q).status_code == 200
    client.put("/api/seed", json={"seed": 4242, "revision": _rev(client)})
    assert client.get("/api/errors", params=q).status_code == 423


# --- Minor: validation answers 422, never 500 ----------------------------------------------


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/api/roc", {"pauc_alpha": -1}),
        ("/api/roc", {"pauc_alpha": 2}),
        ("/api/model/fit", {"family": "logistic", "settings": {"C": "abc"}}),
        ("/api/model/fit", {"family": "logistic", "settings": {"preprocess": {"x": 1}}}),
        (
            "/api/model/fit",
            {"family": "logistic", "criterion": {"name": "target_fpr", "params": {"alpha": "x"}}},
        ),
        ("/api/model/fit", {"family": "logistic", "dup": True}),
        ("/api/rule-search", {"criterion": {"name": "nope"}}),
    ],
)
def test_bad_inputs_are_422(client: TestClient, path: str, body: dict[str, Any]) -> None:
    load_synthetic(client, "D07")
    _confirm(client, [60, 20, 20])
    feats = [r["feature"] for r in client.get("/api/ranking").json()["rows"]]
    payload = dict(body)
    if path == "/api/roc":
        payload["feature"] = feats[0]
    if path == "/api/model/fit":
        payload["features"] = [feats[0], feats[0]] if payload.pop("dup", False) else feats[:2]
        payload["revision"] = _rev(client)
    r = client.post(path, json=payload)
    assert r.status_code == 422, (path, body, r.status_code, r.text)


def test_manual_and_two_feature_degenerate_inputs(client: TestClient) -> None:
    load_synthetic(client, "D07")
    _confirm(client, [60, 20, 20])
    feats = [r["feature"] for r in client.get("/api/ranking").json()["rows"]]
    r = client.post(
        "/api/two-feature/manual",
        json={
            "kind": "line",
            "x": feats[0],
            "y": feats[1],
            "p1": [1.0, 1.0],
            "p2": [1.0, 1.0],
            "positive_side": [0.0, 0.0],
            "revision": _rev(client),
        },
    )
    assert r.status_code == 422
    client.post(
        "/api/model/fit",
        json={
            "family": "logistic",
            "features": feats[:2],
            "settings": {"C": 1.0},
            "revision": _rev(client),
        },
    )
    r = client.get("/api/two-feature", params={"model": "m1", "x": feats[0], "y": feats[0]})
    assert r.status_code == 422


@pytest.mark.parametrize("params", [{"delta": "nan"}, {"delta": -1}, {"offset": -5}])
def test_errors_query_validation(client: TestClient, params: dict[str, Any]) -> None:
    load_synthetic(client, "D07")
    _confirm(client, [60, 20, 20])
    f = _feature(client)
    r = client.get("/api/errors", params={"target": f"feature:{f}", **params})
    assert r.status_code == 422


def test_long_upload_name_is_shortened_and_no_orphan(client: TestClient, home: Path) -> None:
    name = "x" * 300 + ".csv"
    r = client.post(
        "/api/dataset",
        params={"name": name},
        content=b"label,x\n" + b"".join(f"{i % 2},{i}\n".encode() for i in range(40)),
        headers={"content-type": "application/octet-stream"},
    )
    assert r.status_code == 200, r.text
    stored = next((home / "sessions" / r.json()["session_id"] / "input").iterdir())
    assert stored.name.endswith(".csv") and len(stored.name) <= 120
    folders = [p for p in (home / "sessions").iterdir() if p.is_dir()]
    assert all((p / "session.json").is_file() for p in folders)


def test_save_failure_keeps_response_headers(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ecw.api import session as session_mod

    load_synthetic(client)
    f = _feature(client)

    def ro(path: Path, data: bytes) -> None:
        raise PermissionError(13, "denied", str(path))

    monkeypatch.setattr(session_mod, "atomic_write", ro)
    r = client.post(
        "/api/threshold", json={"feature": f, "criterion": "youden", "commit": True, "revision": 0}
    )
    assert "save_failed" in r.json()
    assert r.headers["content-security-policy"] and r.headers["x-content-type-options"]


def test_finished_tasks_are_pruned() -> None:
    from ecw.api.tasks import MAX_FINISHED, TaskManager

    tm = TaskManager()
    ids = [tm.submit("k", str(i), lambda c, p: 1) for i in range(MAX_FINISHED + 30)]
    tm.shutdown()
    tm.prune()
    assert len(tm._tasks) <= MAX_FINISHED  # noqa: SLF001
    assert ids[-1] in tm._tasks  # noqa: SLF001
