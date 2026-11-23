"""M8-T04: dataset upload and mapping (REQ-3-11, REQ-3-13, REQ-4-04, REQ-4-12)."""

from __future__ import annotations

import hashlib
import io
import json
import os
import tempfile
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient

from ecw.api.app import create_app
from ecw.core.io import Limits
from tests.api.conftest import BASE

D02 = Path(__file__).parents[2] / "ecw" / "synth" / "data" / "D02.csv"


def upload(client: TestClient, data: bytes, name: str, **params: str) -> object:
    return client.post(
        "/api/dataset",
        params={"name": name, **params},
        content=data,
        headers={"content-type": "application/octet-stream"},
    )


def test_upload_shipped_csv(client: TestClient, home: Path) -> None:
    data = D02.read_bytes()
    r = upload(client, data, "D02.csv")
    assert r.status_code == 200, r.text
    body = r.json()
    sid = body["session_id"]
    assert len(body["preview"]["rows"]) == 50
    assert body["preview"]["columns"][0] == "row_id"
    assert body["preview"]["rows"][0][0] == 2  # first event is file row 2
    assert body["mapping"]["label"] == "label"
    assert body["analysis_allowed"] is True
    assert isinstance(body["findings"], list)
    assert body["dataset"]["rows"] > 50 and body["revision"] == 0
    stored = home / "sessions" / sid / "input" / "D02.csv"
    assert hashlib.sha256(stored.read_bytes()).hexdigest() == hashlib.sha256(data).hexdigest()


def _snapshot(*dirs: Path) -> set[str]:
    out: set[str] = set()
    for d in dirs:
        for root, _dirs, files in os.walk(d):
            out |= {os.path.join(root, f) for f in files}
    return out


def test_upload_creates_no_file_outside_home(
    client: TestClient, home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A private "system temp" for this process: other programs on the machine also write
    # to the real one, so it cannot be snapshotted reliably.
    sys_tmp = tmp_path / "system_temp"
    sys_tmp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(sys_tmp))
    for var in ("TMP", "TEMP", "TMPDIR"):
        monkeypatch.setenv(var, str(sys_tmp))
    before_local = _snapshot(tmp_path)
    big = D02.read_bytes() * 30  # several MB: more than any in-memory spool
    assert upload(client, big, "big.csv").status_code == 200
    assert list(sys_tmp.iterdir()) == []
    new_local = _snapshot(tmp_path) - before_local
    assert new_local and all(Path(p).is_relative_to(home) for p in new_local)


def _two_sheet_xlsx() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "notes"
    ws.append(["just", "notes"])
    ev = wb.create_sheet("events")
    ev.append(["label", "x"])
    for i in range(40):
        ev.append([i % 2, i * 0.5])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_multi_sheet_excel_asks_for_a_sheet(client: TestClient) -> None:
    r = upload(client, _two_sheet_xlsx(), "book.xlsx")
    assert r.status_code == 200
    body = r.json()
    assert body["needs_sheet"] is True and body["sheets"] == ["notes", "events"]
    r2 = client.post("/api/dataset/sheet", json={"sheet": "events"})
    assert r2.status_code == 200, r2.text
    assert r2.json()["mapping"]["label"] == "label"
    assert r2.json()["dataset"]["rows"] == 40


def test_put_mapping_revalidates(client: TestClient) -> None:
    body = upload(client, D02.read_bytes(), "D02.csv").json()
    mapping = body["mapping"]
    feature = next(c for c, r in mapping["roles"].items() if r == "feature")
    mapping["roles"][feature] = "ignore"
    r = client.put("/api/mapping", json={"revision": 0, "mapping": mapping})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["mapping"]["roles"][feature] == "ignore"
    assert out["revision"] == 1
    assert "findings" in out and "analysis_allowed" in out


def test_put_mapping_with_stale_revision(client: TestClient) -> None:
    body = upload(client, D02.read_bytes(), "D02.csv").json()
    r = client.put("/api/mapping", json={"revision": 5, "mapping": body["mapping"]})
    assert r.status_code == 409
    assert r.json()["error"]["message"] == "Session changed elsewhere. Reload to continue."


def test_put_mapping_rejects_unknown_columns(client: TestClient) -> None:
    body = upload(client, D02.read_bytes(), "D02.csv").json()
    m = body["mapping"]
    m["roles"]["nope"] = "feature"
    r = client.put("/api/mapping", json={"revision": 0, "mapping": m})
    assert r.status_code == 422
    assert set(r.json()["error"]) == {"code", "message", "action"}


@pytest.mark.parametrize(
    ("data", "rule"),
    [
        (b"", "V1"),  # empty file
        (b"label,x\n", "V2"),  # header only: no rows
        (b"x,y\n1,2\n3,4\n5,6\n", "V3"),  # no label column
    ],
)
def test_blocking_errors_disallow_analysis(client: TestClient, data: bytes, rule: str) -> None:
    r = upload(client, data, "bad.csv")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["analysis_allowed"] is False
    assert any(f["severity"] == "error" for f in body["findings"])


def test_file_over_limit_is_413(home: Path) -> None:
    app = create_app(limits=Limits(max_bytes=1000))
    with TestClient(app, base_url=BASE, client=("127.0.0.1", 50000)) as c:
        r = upload(c, b"label,x\n" + b"1,0.5\n" * 400, "big.csv")
    assert r.status_code == 413
    err = r.json()["error"]
    assert "the limit is" in err["message"] and err["action"]
    sessions = home / "sessions"
    assert not sessions.exists() or not any(sessions.glob("*/session.json"))


def test_synthetic_dataset_loads_the_same_way(client: TestClient) -> None:
    r = client.post("/api/dataset/synthetic", json={"id": "D02"})
    assert r.status_code == 200, r.text
    body = r.json()
    up = upload(client, D02.read_bytes(), "D02.csv").json()
    assert body["dataset"]["rows"] == up["dataset"]["rows"]
    assert body["preview"]["rows"] == up["preview"]["rows"]
    assert body["mapping"] == up["mapping"]


def test_unknown_synthetic_id_is_404(client: TestClient) -> None:
    r = client.post("/api/dataset/synthetic", json={"id": "D99"})
    assert r.status_code == 404
    assert "D02" in r.json()["error"]["action"]


def test_mapping_without_a_session_is_refused(client: TestClient) -> None:
    r = client.put("/api/mapping", json={"revision": 0, "mapping": {}})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "no_session"


def test_upload_name_is_required(client: TestClient) -> None:
    r = client.post("/api/dataset", content=b"label,x\n1,2\n")
    assert r.status_code == 422
    assert json.loads(r.text)["error"]["code"]


def test_feature_order_follows_the_file(client: TestClient) -> None:
    data = b"label,zeta,alpha,mid\n" + b"".join(
        f"{i % 2},{i},{i * 2},{i % 7}\n".encode() for i in range(60)
    )
    upload(client, data, "order.csv")
    feats = [r["feature"] for r in client.get("/api/profile").json()["features"]]
    assert set(feats) == {"zeta", "alpha", "mid"}
    a = client.app.state.workspace.active  # type: ignore[attr-defined]
    assert a.dataset().features == ("zeta", "alpha", "mid")


def test_get_dataset_returns_active(client: TestClient) -> None:
    assert client.get("/api/dataset").status_code == 409
    up = upload(client, D02.read_bytes(), "D02.csv").json()
    got = client.get("/api/dataset").json()
    assert got["session_id"] == up["session_id"] and got["mapping"] == up["mapping"]


def test_label_counts_and_handling_in_response(client: TestClient) -> None:
    data = b"label,x\n" + b"".join(
        f"{'yes' if i % 3 == 0 else 'no'},{i if i % 7 else ''}\n".encode() for i in range(60)
    )
    body = upload(client, data, "h.csv").json()
    assert body["label_counts"] == {"yes": 20, "no": 40}
    h = {r["feature"]: r for r in body["handling_summary"]}
    assert h["x"]["missing"]["policy"] == "exclude" and h["x"]["missing"]["cells"] == 9


def test_put_handling_is_undoable_and_revalidates(client: TestClient) -> None:
    data = b"label,x\n" + b"".join(f"{i % 2},{i if i % 7 else ''}\n".encode() for i in range(60))
    upload(client, data, "h.csv")
    r = client.put(
        "/api/handling", json={"revision": 0, "handling": {"missing": {"x": "impute_median"}}}
    )
    assert r.status_code == 200, r.text
    h = {row["feature"]: row for row in r.json()["handling_summary"]}
    assert h["x"]["missing"]["policy"] == "impute_median" and r.json()["revision"] == 1
    assert client.post("/api/session/undo", json={"revision": 1}).status_code == 200
    h2 = {row["feature"]: row for row in client.get("/api/dataset").json()["handling_summary"]}
    assert h2["x"]["missing"]["policy"] == "exclude"


def test_put_handling_rejects_bad_policy(client: TestClient) -> None:
    upload(client, D02.read_bytes(), "D02.csv")
    r = client.put("/api/handling", json={"revision": 0, "handling": {"missing": {"x": "zap"}}})
    assert r.status_code == 422


def test_changing_label_column_infers_positive(client: TestClient) -> None:
    data = b"label,other,x\n" + b"".join(
        f"{i % 2},{'a' if i % 3 else 'b'},{i}\n".encode() for i in range(60)
    )
    body = upload(client, data, "l.csv").json()
    m = body["mapping"]
    m["roles"]["label"], m["roles"]["other"] = "ignore", "label"
    m["label"] = "other"
    out = client.put("/api/mapping", json={"revision": 0, "mapping": m}).json()
    assert out["mapping"]["label"] == "other"
    assert {out["mapping"]["positive"], out["mapping"]["negative"]} == {"a", "b"}
    assert out["label_counts"] == {"a": 40, "b": 20}


def test_blocked_dataset_says_why(client: TestClient) -> None:
    upload(client, b"x,y\n1,2\n3,4\n5,6\n", "bad.csv")
    r = client.get("/api/profile")
    assert r.status_code == 409 and r.json()["error"]["code"] == "analysis_blocked"
