"""M8-T05: profile endpoints (REQ-3-13 GET /profile)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from ecw.core.profile import (
    DATA_PART_LABEL,
    correlation,
    distribution,
    feature_table,
    sort_rows,
    summary,
)
from ecw.core.ranking import with_separation
from tests.api.helpers import core_dataset, load_synthetic, same


def test_profile_equals_core(client: TestClient, home: Path) -> None:
    sid = load_synthetic(client)["session_id"]
    r = client.get("/api/profile")
    assert r.status_code == 200, r.text
    ds, excluded = core_dataset(home, sid)
    body = r.json()
    assert same(body["summary"], summary(ds))
    assert same(body["features"], sort_rows(with_separation(feature_table(ds, excluded), ds)))
    assert body["data_part"] == DATA_PART_LABEL


def test_feature_distribution(client: TestClient, home: Path) -> None:
    sid = load_synthetic(client)["session_id"]
    ds, _ = core_dataset(home, sid)
    name = ds.features[0]
    r = client.get(f"/api/profile/feature/{name}")
    assert r.status_code == 200
    body = r.json()
    assert same(body, distribution(ds, name))
    assert {"edges", "pos_counts", "pos_kde", "pos_box"} <= set(body)
    assert body["data_part"] == DATA_PART_LABEL


def test_unknown_feature_is_404(client: TestClient) -> None:
    load_synthetic(client)
    r = client.get("/api/profile/feature/nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "unknown_feature"


def test_correlation(client: TestClient, home: Path) -> None:
    sid = load_synthetic(client, "D07")["session_id"]
    ds, _ = core_dataset(home, sid)
    r = client.get("/api/profile/correlation")
    assert r.status_code == 200
    body = r.json()
    assert same(body, correlation(ds))
    assert body["data_part"] == DATA_PART_LABEL


def test_profile_without_dataset(client: TestClient) -> None:
    r = client.get("/api/profile")
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_session"
