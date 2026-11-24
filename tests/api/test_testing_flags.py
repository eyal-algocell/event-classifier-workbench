"""Test-only flags exist only when the server starts with ECW_TEST_MODE=1."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ecw.api.app import create_app
from tests.api.conftest import BASE


def test_flags_absent_by_default(client: TestClient) -> None:
    assert client.post("/api/_test/flags", json={"delay_ms": 1}).status_code in (404, 405)


def test_flags_fail_and_delay_in_test_mode(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ECW_TEST_MODE", "1")
    with TestClient(create_app(), base_url=BASE, client=("127.0.0.1", 1)) as c:
        assert c.post("/api/_test/flags", json={"fail": ["/api/health"]}).status_code == 200
        r = c.get("/api/health")
        assert r.status_code == 503 and r.json()["error"]["action"]
        c.post("/api/_test/flags", json={})
        assert c.get("/api/health").status_code == 200


def test_corrupt_flag_returns_an_unexpected_body(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """M9-T22: a malformed (but 200) response, to exercise the UI's error boundary."""
    monkeypatch.setenv("ECW_TEST_MODE", "1")
    with TestClient(create_app(), base_url=BASE, client=("127.0.0.1", 1)) as c:
        c.post("/api/_test/flags", json={"corrupt": ["/api/health"]}).raise_for_status()
        r = c.get("/api/health")
        assert r.status_code == 200 and r.json() == {"unexpected": True}
        c.post("/api/_test/flags", json={})
        assert c.get("/api/health").json() != {"unexpected": True}
