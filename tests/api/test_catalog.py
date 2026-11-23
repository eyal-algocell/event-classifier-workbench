"""M8-T12: catalog, explanations, synthetic list (REQ-6-01, REQ-6.1-02, REQ-10.2-01)."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from ecw.core.catalog import load_catalog, your_data
from ecw.synth import registered_ids
from tests.api.helpers import load_synthetic

DATA = Path(__file__).parents[2] / "ecw" / "synth" / "data"


def test_catalog_is_metrics_yaml_unchanged(client: TestClient) -> None:
    assert client.get("/api/catalog").json() == json.loads(json.dumps(load_catalog()))


def test_explain_substitutes_live_counts(client: TestClient) -> None:
    load_synthetic(client)
    f = client.get("/api/ranking").json()["rows"][0]["feature"]
    t = client.post("/api/threshold", json={"feature": f}).json()
    c = t["confusion"]["counts"]
    r = client.get("/api/explain/tpr", params={"target": f"feature:{f}"})
    assert r.status_code == 200, r.text
    body = r.json()
    entry = load_catalog()["tpr"]
    line, sentence = your_data("tpr", tp=c["tp"], fp=c["fp"], fn=c["fn"], tn=c["tn"], mode="guided")
    assert body["your_data"] == {"formula": line, "sentence": sentence}
    for k in ("name", "meaning", "formula", "when_it_matters", "pitfall"):
        assert body[k] == entry[k]


def test_explain_without_target_has_no_live_counts(client: TestClient) -> None:
    body = client.get("/api/explain/mcc").json()
    assert body["your_data"] is None and body["name"] == load_catalog()["mcc"]["name"]


def test_unknown_metric_404_lists_keys(client: TestClient) -> None:
    r = client.get("/api/explain/nope")
    assert r.status_code == 404
    assert "tpr" in r.json()["error"]["action"]


def test_synthetic_list(client: TestClient) -> None:
    body = client.get("/api/synthetic").json()["datasets"]
    ids = [d["id"] for d in body]
    assert ids == list(registered_ids())
    d02 = next(d for d in body if d["id"] == "D02")
    truth = json.loads((DATA / "D02.truth.json").read_text(encoding="utf-8"))
    assert d02["name"] == truth["name"] and d02["demonstrates"] == truth["demonstrates"]


def test_explain_with_explicit_counts(client: TestClient) -> None:
    r = client.get("/api/explain/tpr", params={"tp": 91, "fp": 23, "fn": 9, "tn": 977})
    assert r.status_code == 200
    line, sentence = your_data("tpr", tp=91, fp=23, fn=9, tn=977, mode="guided")
    assert r.json()["your_data"] == {"formula": line, "sentence": sentence}


def test_explain_counts_must_be_complete(client: TestClient) -> None:
    r = client.get("/api/explain/tpr", params={"tp": 91})
    assert r.status_code == 422
