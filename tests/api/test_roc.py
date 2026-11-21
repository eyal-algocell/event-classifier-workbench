"""M8-T06: ROC and ranking endpoints (REQ-3-13 POST /roc, REQ-5.5-01)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ecw.api.routes import single
from ecw.core.ci import delong
from ecw.core.direction import resolve_direction
from ecw.core.ranking import pairwise_delong, rank_features
from ecw.core.roc import auc, average_precision, confusion_curve, partial_auc, pr_curve
from tests.api.helpers import core_dataset, load_synthetic, same, unpack


def test_roc_equals_core(client: TestClient, home: Path) -> None:
    sid = load_synthetic(client)["session_id"]
    ds, _ = core_dataset(home, sid)
    name = ds.features[0]
    r = client.post("/api/roc", json={"feature": name})
    assert r.status_code == 200, r.text
    body = r.json()
    v = ds.feature(name)
    d = resolve_direction(v.values, v.y)
    c = confusion_curve(v.values, v.y, d.direction)
    assert body["direction"] == d.direction and body["badge"] == d.badge
    assert body["auc"] == pytest.approx(auc(c), abs=0) and body["auc"] == d.corrected_auc
    assert same(body["auc_ci"], delong(v.values, v.y, d.direction).ci())
    p = partial_auc(c, 0.1)
    assert body["pauc"] == {"raw": p.raw, "standardized": p.standardized, "alpha": p.alpha}
    assert body["ap"] == average_precision(c)
    pr = pr_curve(c)
    assert unpack(body["pr"]["recall"]) == pr.recall.tolist()
    assert unpack(body["pr"]["precision"]) == pr.precision.tolist()
    assert unpack(body["grid"]["thresholds"]) == c.thresholds.tolist()
    assert unpack(body["grid"]["tp"]) == c.tp.tolist()
    assert unpack(body["grid"]["fp"]) == c.fp.tolist()
    assert unpack(body["roc"]["fpr"]) == (c.fp / c.N).tolist()
    assert body["part"] == "all data"


def test_direction_lock(client: TestClient, home: Path) -> None:
    sid = load_synthetic(client)["session_id"]
    ds, _ = core_dataset(home, sid)
    name = ds.features[0]
    up = client.post("/api/roc", json={"feature": name, "direction_mode": "upper"}).json()
    lo = client.post("/api/roc", json={"feature": name, "direction_mode": "lower"}).json()
    assert up["direction"] == "upper" and lo["direction"] == "lower"
    assert up["auc"] == pytest.approx(1 - lo["auc"], abs=1e-12)


def test_large_grids_are_packed(client: TestClient) -> None:
    load_synthetic(client, "D17")
    feats = client.get("/api/ranking").json()["rows"]
    name = feats[0]["feature"]
    body = client.post("/api/roc", json={"feature": name}).json()
    assert isinstance(body["grid"]["thresholds"], dict)
    assert body["grid"]["thresholds"]["dtype"] == "float64"
    assert len(unpack(body["grid"]["thresholds"])) > 5000


def test_small_grids_are_plain_lists(client: TestClient, home: Path) -> None:
    sid = load_synthetic(client, "D01")["session_id"]
    ds, _ = core_dataset(home, sid)
    v = ds.feature(ds.features[0])
    assert len(v.values) < 5000
    body = client.post("/api/roc", json={"feature": ds.features[0]}).json()
    assert isinstance(body["grid"]["tp"], list) and isinstance(body["roc"]["fpr"], list)


def test_test_part_is_locked(client: TestClient, home: Path) -> None:
    sid = load_synthetic(client)["session_id"]
    ds, _ = core_dataset(home, sid)
    r = client.post("/api/roc", json={"feature": ds.features[0], "part": "test"})
    assert r.status_code == 423
    assert r.json()["error"]["code"] == "test_locked"


def test_ranking_equals_core(client: TestClient, home: Path) -> None:
    sid = load_synthetic(client, "D07")["session_id"]
    ds, excluded = core_dataset(home, sid)
    body = client.get("/api/ranking").json()
    assert same(body["rows"], rank_features(ds, excluded=excluded))
    assert "pairwise" not in body


def test_ranking_pairwise_in_expert_query(client: TestClient, home: Path) -> None:
    sid = load_synthetic(client, "D07")["session_id"]
    ds, excluded = core_dataset(home, sid)
    body = client.get("/api/ranking", params={"pairwise": 5}).json()
    rows = rank_features(ds, excluded=excluded)
    assert same(body["pairwise"], pairwise_delong(ds, rows, 5))


def test_second_identical_call_is_cached(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    load_synthetic(client)
    calls: list[int] = []
    real = single.rank_features

    def spy(*a: object, **k: object) -> object:
        calls.append(1)
        return real(*a, **k)  # type: ignore[arg-type]

    monkeypatch.setattr(single, "rank_features", spy)
    a = client.get("/api/ranking").json()
    b = client.get("/api/ranking").json()
    assert a == b and len(calls) == 1

    roc_calls: list[int] = []
    real_curve = single.confusion_curve

    def spy_curve(*a: object, **k: object) -> object:
        roc_calls.append(1)
        return real_curve(*a, **k)  # type: ignore[arg-type]

    monkeypatch.setattr(single, "confusion_curve", spy_curve)
    feature = a["rows"][0]["feature"]
    client.post("/api/roc", json={"feature": feature})
    n = len(roc_calls)
    client.post("/api/roc", json={"feature": feature})
    assert n >= 1 and len(roc_calls) == n


def test_unknown_feature(client: TestClient) -> None:
    load_synthetic(client)
    r = client.post("/api/roc", json={"feature": "nope"})
    assert r.status_code == 404
