"""M9 API additions for Combine: comparison curves, rounding, contributions in the error table."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.helpers import load_synthetic


def _setup(client: TestClient) -> list[str]:
    load_synthetic(client, "D07")
    client.post("/api/split", json={"mode": "stratified", "confirm": True, "revision": 0})
    feats = [r["feature"] for r in client.get("/api/ranking").json()["rows"]]
    rev = client.get("/api/session").json()["revision"]
    r = client.post(
        "/api/model/fit",
        json={"family": "logistic", "features": feats[:2], "settings": {"C": 1.0}, "revision": rev},
    )
    assert r.status_code == 200, r.text
    return feats


def test_comparison_has_roc_curves(client: TestClient) -> None:
    _setup(client)
    comp = client.get("/api/models").json()["comparison"]
    names = [r["name"] for r in comp["rows"]]
    assert set(comp["roc"]) == set(names)
    fpr, tpr = comp["roc"][names[0]]["fpr"], comp["roc"][names[0]]["tpr"]
    assert fpr[0] == 0.0 and tpr[-1] == 1.0 and len(fpr) == len(tpr)


def test_rounding_endpoint(client: TestClient) -> None:
    _setup(client)
    r = client.get("/api/model/m1/rounding", params={"digits": 1})
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    assert set(body["changes"]) >= {"auc", "tpr", "fpr"}
    assert isinstance(body["threshold_crossed"], bool)
    assert body["digits"] == 1 and body["formula"].startswith("score = ")
    assert client.get("/api/model/m1/rounding", params={"digits": 0}).status_code == 422


def test_rounding_refuses_rule_models(client: TestClient) -> None:
    feats = _setup(client)
    rev = client.get("/api/session").json()["revision"]
    client.post(
        "/api/model/fit",
        json={"family": "tree", "features": feats[:2], "settings": {"depth": 2}, "revision": rev},
    )
    assert client.get("/api/model/m2/rounding", params={"digits": 2}).status_code == 422


def test_error_rows_carry_contributions_for_linear_models(client: TestClient) -> None:
    _setup(client)
    page = client.get(
        "/api/errors", params={"target": "model:m1", "part": "validation", "tab": "all", "limit": 5}
    ).json()
    row = page["rows"][0]
    assert isinstance(row["contributions"], list) and row["contributions"]
    total = sum(c["value"] for c in row["contributions"])
    assert row["contributions_baseline"] is not None
    assert total == pytest.approx(row["score"] - row["contributions_baseline"], abs=1e-9)


def test_error_rows_without_contributions_for_rules(client: TestClient) -> None:
    _setup(client)
    f = client.get("/api/ranking").json()["rows"][0]["feature"]
    page = client.get(
        "/api/errors", params={"target": f"feature:{f}", "part": "validation", "limit": 3}
    ).json()
    assert page["rows"][0]["contributions"] is None
