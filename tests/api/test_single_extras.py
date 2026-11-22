"""M9 API additions for the Single feature screen: part histograms, the band form,
analysis settings and deployment precision."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from ecw.core.metrics import adjust_for_prevalence
from ecw.core.profile import distribution
from ecw.core.rules import BandRule
from ecw.core.split import SplitConfig, SplitMode, split
from tests.api.helpers import core_dataset, load_synthetic, same


def _rev(c: TestClient) -> int:
    return int(c.get("/api/session").json()["revision"])


def test_distribution_on_train_after_split(client: TestClient, home: Path) -> None:
    sid = load_synthetic(client)["session_id"]
    f = client.get("/api/ranking").json()["rows"][0]["feature"]
    before = client.post("/api/distribution", json={"feature": f}).json()
    assert before["part"] == "all data"
    client.post("/api/split", json={"mode": "stratified", "confirm": True, "revision": 0})
    after = client.post("/api/distribution", json={"feature": f}).json()
    assert after["part"] == "Train"
    ds, _ = core_dataset(home, sid)
    tr = split(SplitConfig(SplitMode.STRATIFIED, 60, 20, 20, 20261120), ds.y).mask(0)
    from dataclasses import replace

    sub = replace(ds, X=ds.X[tr], y=ds.y[tr], row_ids=ds.row_ids[tr])
    core = distribution(sub, f)
    assert same(after["pos_counts"], core["pos_counts"]) and same(after["edges"], core["edges"])
    assert client.post("/api/distribution", json={"feature": f, "part": "test"}).status_code == 423


def test_band_result_equals_core(client: TestClient, home: Path) -> None:
    sid = load_synthetic(client)["session_id"]
    f = client.get("/api/ranking").json()["rows"][0]["feature"]
    ds, _ = core_dataset(home, sid)
    v = ds.feature(f)
    a, b = (float(q) for q in np.quantile(v.values, [0.3, 0.7]))
    r = client.post("/api/band", json={"feature": f, "mode": "inside", "a": a, "b": b})
    assert r.status_code == 200, r.text
    out = r.json()
    lo, hi = out["a"], out["b"]
    assert lo <= hi
    rule = BandRule.from_data("inside", lo, hi, v.values)
    pred = rule.predict(v.values)
    tp = int((pred & (v.y == 1)).sum())
    fp = int((pred & (v.y == 0)).sum())
    assert out["confusion"]["counts"]["tp"] == tp and out["confusion"]["counts"]["fp"] == fp
    assert out["rule"] == rule.text(f)
    assert out["form"] == "band"


def test_band_swapped_edges_are_ordered(client: TestClient) -> None:
    load_synthetic(client)
    f = client.get("/api/ranking").json()["rows"][0]["feature"]
    out = client.post("/api/band", json={"feature": f, "mode": "outside", "a": 2.0, "b": -1.0}).json()
    assert out["a"] <= out["b"]


def test_settings_target_fpr_and_deployment_precision(client: TestClient) -> None:
    load_synthetic(client)
    f = client.get("/api/ranking").json()["rows"][0]["feature"]
    r = client.put("/api/settings", json={"revision": 0, "target_fpr": 0.05,
                                          "deployment_prevalence": 0.01})
    assert r.status_code == 200, r.text
    t = client.post("/api/threshold", json={"feature": f}).json()
    c = t["confusion"]["counts"]
    want = adjust_for_prevalence(tp=c["tp"], fp=c["fp"], fn=c["fn"], tn=c["tn"], prevalence=0.01)
    assert t["deployment"]["prevalence"] == 0.01
    assert t["deployment"]["precision"] == pytest.approx(want["deployment"]["precision"])
    assert t["deployment"]["npv"] == pytest.approx(want["deployment"]["npv"])
    assert client.get("/api/session").json()["can_undo"]


def test_settings_validation(client: TestClient) -> None:
    load_synthetic(client)
    for body in ({"target_fpr": 0}, {"target_fpr": 1.5}, {"deployment_prevalence": 1}):
        r = client.put("/api/settings", json={"revision": _rev(client), **body})
        assert r.status_code == 422, body


def test_pr_promotion_flag(client: TestClient) -> None:
    load_synthetic(client, "D05")
    f = client.get("/api/ranking").json()["rows"][0]["feature"]
    assert client.post("/api/roc", json={"feature": f}).json()["pr_promoted"] is True
    load_synthetic(client, "D02")
    f = client.get("/api/ranking").json()["rows"][0]["feature"]
    assert client.post("/api/roc", json={"feature": f}).json()["pr_promoted"] is False
