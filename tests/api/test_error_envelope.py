"""M8-T14: error envelope (REQ-15-12, REQ-10.4-05)."""

from __future__ import annotations

import importlib
import pkgutil
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

import ecw.core
from ecw.api.app import create_app
from ecw.core.exceptions import EcwError
from tests.api.conftest import BASE
from tests.api.helpers import load_synthetic

EXPECTED = {
    "Cancelled",
    "GroupColumnRequired",
    "MappingError",
    "NotInThisVersion",
    "SheetChoiceRequired",
    "TableReadError",
    "TestLocked",
    "TooManyFeatures",
}


def _envelope_ok(r: Any) -> bool:
    if 200 <= r.status_code < 300:
        return True
    try:
        e = r.json()["error"]
    except (ValueError, KeyError, TypeError):
        return False
    return set(e) == {"code", "message", "action"} and bool(e["message"]) and bool(e["action"])


def test_every_core_error_declares_code_and_action() -> None:
    found: dict[str, type] = {}
    for mod in pkgutil.walk_packages(ecw.core.__path__, "ecw.core."):
        m = importlib.import_module(mod.name)
        for v in vars(m).values():
            if isinstance(v, type) and issubclass(v, EcwError) and v is not EcwError:
                found[v.__name__] = v
    assert set(found) == EXPECTED
    for cls in found.values():
        assert isinstance(cls.code, str) and cls.code
        assert isinstance(cls.action, str) and cls.action
        assert 400 <= cls.status < 500


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", "/api/nope", None),
        ("post", "/api/health", None),
        ("put", "/api/mapping", {"revision": "x"}),
        ("post", "/api/threshold", {"feature": "f"}),
        ("get", "/api/profile", None),
        ("post", "/api/split", {"mode": 3}),
    ],
)
def test_non_2xx_bodies_use_the_envelope(
    client: TestClient, method: str, path: str, body: Any
) -> None:
    r = client.request(method.upper(), path, json=body)
    assert r.status_code >= 400 and _envelope_ok(r), r.text


def test_unexpected_exception_is_500_with_log(home: Path) -> None:
    app: FastAPI = create_app()

    @app.get("/api/boom")
    def boom() -> None:
        raise RuntimeError("secret internal detail")

    with TestClient(
        app, base_url=BASE, client=("127.0.0.1", 1), raise_server_exceptions=False
    ) as c:
        r = c.get("/api/boom")
    assert r.status_code == 500
    e = r.json()["error"]
    assert e["code"] == "internal"
    assert "secret internal detail" not in r.text and "Traceback" not in r.text
    assert e["action"].startswith("Save your session and report this with the log file at ")
    logs = list((home / "logs").glob("*.log"))
    assert logs and "secret internal detail" in logs[0].read_text(encoding="utf-8")
    assert "Traceback" in logs[0].read_text(encoding="utf-8")


def test_core_error_raised_in_route_maps_to_envelope(home: Path) -> None:
    from ecw.core.split import NotInThisVersion

    app = create_app()

    @app.get("/api/v2")
    def v2() -> None:
        raise NotInThisVersion("Time-ordered split is not available in this version.")

    with TestClient(app, base_url=BASE, client=("127.0.0.1", 1)) as c:
        r = c.get("/api/v2")
    assert r.status_code == 422 and r.json()["error"]["code"] == "not_in_this_version"


json_values = st.recursive(
    st.none()
    | st.booleans()
    | st.integers(-(10**6), 10**6)
    | st.floats(allow_nan=False, allow_infinity=False)
    | st.text(max_size=12),
    lambda inner: (
        st.lists(inner, max_size=4) | st.dictionaries(st.text(max_size=8), inner, max_size=4)
    ),
    max_leaves=10,
)


def _bodies(keys: list[str]) -> st.SearchStrategy[dict[str, Any]]:
    return st.dictionaries(st.sampled_from(keys) | st.text(max_size=6), json_values, max_size=6)


THRESHOLD_KEYS = [
    "feature",
    "criterion",
    "params",
    "index",
    "value",
    "direction_mode",
    "commit",
    "revision",
]
SPLIT_KEYS = [
    "mode",
    "proportions",
    "dividers",
    "seed",
    "k",
    "feature",
    "preview",
    "confirm",
    "revision",
]


@settings(
    max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(body=_bodies(THRESHOLD_KEYS))
def test_fuzz_threshold_always_enveloped(client: TestClient, body: dict[str, Any]) -> None:
    if client.app.state.workspace.active is None:  # type: ignore[attr-defined]
        load_synthetic(client)
    r = client.post("/api/threshold", json=body)
    assert r.status_code != 500 and _envelope_ok(r), (body, r.text)


@settings(
    max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(body=_bodies(SPLIT_KEYS))
def test_fuzz_split_always_enveloped(client: TestClient, body: dict[str, Any]) -> None:
    if client.app.state.workspace.active is None:  # type: ignore[attr-defined]
        load_synthetic(client)
    r = client.post("/api/split", json=body)
    assert r.status_code != 500 and _envelope_ok(r), (body, r.text)
