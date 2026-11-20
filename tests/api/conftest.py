"""API test fixtures: an app on a temporary ECW_HOME, called as a loopback client."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ecw.api.app import create_app

BASE = "http://127.0.0.1:8765"


@pytest.fixture()
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    h = tmp_path / "ecw_home"
    monkeypatch.setenv("ECW_HOME", str(h))
    return h


@pytest.fixture()
def client(home: Path) -> Iterator[TestClient]:
    with TestClient(create_app(), base_url=BASE, client=("127.0.0.1", 50000)) as c:
        yield c
