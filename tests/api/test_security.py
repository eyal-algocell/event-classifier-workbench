"""M8-T01: app factory and security middleware (REQ-3-08, REQ-3-09, REQ-3-03)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ecw.api.app import build_server_config, create_app, serve
from tests.api.conftest import BASE


def test_csp_on_every_response(client: TestClient) -> None:
    for path in ("/api/health", "/api/does-not-exist"):
        r = client.get(path)
        csp = r.headers["content-security-policy"]
        parts = {p.strip().split(" ", 1)[0]: p.strip() for p in csp.split(";") if p.strip()}
        assert parts["default-src"] == "default-src 'self'"
        assert parts["connect-src"] == "connect-src 'self'"
        assert parts["frame-ancestors"] == "frame-ancestors 'none'"
        assert "http" not in csp and "*" not in csp  # no external origin
        assert r.headers["x-content-type-options"] == "nosniff"


def test_health_returns_version(client: TestClient) -> None:
    from ecw import __version__

    assert client.get("/api/health").json() == {"status": "ok", "version": __version__}


@pytest.mark.parametrize("host", ["evil.example", "evil.example:8765", "127.0.0.1.evil.example"])
def test_foreign_host_header_is_rejected(client: TestClient, host: str) -> None:
    r = client.get("/api/health", headers={"host": host})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "bad_host"


@pytest.mark.parametrize("host", ["127.0.0.1:8765", "localhost:8765", "127.0.0.1", "[::1]:8765"])
def test_loopback_host_header_is_accepted(client: TestClient, host: str) -> None:
    assert client.get("/api/health", headers={"host": host}).status_code == 200


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_state_change_from_foreign_origin_is_rejected(client: TestClient, method: str) -> None:
    r = client.request(method.upper(), "/api/health", headers={"origin": "https://evil.example"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "bad_origin"


def test_same_origin_state_change_passes_the_origin_check(client: TestClient) -> None:
    r = client.post("/api/health", headers={"origin": BASE})
    assert r.status_code != 403  # 405: the route exists only for GET


def test_null_origin_is_rejected(client: TestClient) -> None:
    assert client.post("/api/health", headers={"origin": "null"}).status_code == 403


@pytest.mark.parametrize("addr", ["10.0.0.5", "192.168.1.20", "testclient", "8.8.8.8"])
def test_non_loopback_client_is_rejected(home: Path, addr: str) -> None:
    with TestClient(create_app(), base_url=BASE, client=(addr, 50000)) as c:
        r = c.get("/api/health")
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "not_loopback"


def test_ipv6_loopback_client_is_accepted(home: Path) -> None:
    with TestClient(create_app(), base_url=BASE, client=("::1", 50000)) as c:
        assert c.get("/api/health").status_code == 200


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.2", "localhost"])  # noqa: S104 - must be refused
def test_serve_refuses_other_hosts(host: str) -> None:
    with pytest.raises(ValueError, match="ECW binds to 127.0.0.1 only"):
        serve(host=host)


def test_server_config_binds_loopback() -> None:
    cfg = build_server_config(port=8765)
    assert cfg.host == "127.0.0.1"
    assert cfg.port == 8765


def test_no_cors_headers(client: TestClient) -> None:
    r = client.get("/api/health", headers={"origin": BASE})
    assert not any(h.lower().startswith("access-control-") for h in r.headers)
    pre = client.options(
        "/api/health",
        headers={"origin": "https://evil.example", "access-control-request-method": "POST"},
    )
    assert not any(h.lower().startswith("access-control-") for h in pre.headers)
