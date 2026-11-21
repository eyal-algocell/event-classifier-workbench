"""M8-T15: endpoint determinism (REQ-3-14, REQ-15-11 same platform, P11 models)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.api.helpers import load_synthetic

ROOT = Path(__file__).parents[2]


def _run(tmp: Path, name: str) -> bytes:
    home, out = tmp / f"home_{name}", tmp / f"{name}.json"
    subprocess.run(
        [sys.executable, "-m", "tests.api.determinism_script", str(home), str(out)],
        cwd=ROOT,
        check=True,
        timeout=600,
    )
    return out.read_bytes()


@pytest.mark.slow
def test_two_fresh_processes_give_identical_bodies(tmp_path: Path) -> None:
    a, b = _run(tmp_path, "a"), _run(tmp_path, "b")
    assert len(a) > 10_000
    assert a == b


def _rev(c: TestClient) -> int:
    return int(c.get("/api/session").json()["revision"])


def test_seed_changes_split_and_bootstrap(client: TestClient) -> None:
    load_synthetic(client, "D07")
    f = client.get("/api/ranking").json()["rows"][0]["feature"]

    def snapshot() -> tuple[object, object]:
        sp = client.post("/api/split", json={"mode": "random", "preview": True}).json()
        ci = client.post("/api/uncertainty", json={"target": {"feature": f}}).json()
        return sp["parts"], ci["fixed"]["tpr"]["ci"]

    first = snapshot()
    r = client.put("/api/seed", json={"seed": 12345, "revision": _rev(client)})
    assert r.status_code == 200, r.text
    second = snapshot()
    assert first[0] != second[0] and first[1] != second[1]


def test_seed_is_undoable_and_shown(client: TestClient) -> None:
    load_synthetic(client)
    default = client.get("/api/session").json()["seed"]
    client.put("/api/seed", json={"seed": 777, "revision": 0})
    assert client.get("/api/session").json()["seed"] == 777
    client.post("/api/session/undo", json={"revision": 1})
    assert client.get("/api/session").json()["seed"] == default


def test_seed_must_be_a_non_negative_integer(client: TestClient) -> None:
    load_synthetic(client)
    assert client.put("/api/seed", json={"seed": -1, "revision": 0}).status_code == 422
