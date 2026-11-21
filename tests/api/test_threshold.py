"""M8-T07: threshold endpoint (REQ-3-13, REQ-5-01, REQ-15-01 server half, REQ-9-01)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from ecw.core.ci import metric_cis
from ecw.core.criteria import ConfusionPoints, CriterionSpec, choose, snap
from ecw.core.direction import resolve_direction
from ecw.core.format import operating_point_sentence
from ecw.core.metrics import compute
from ecw.core.roc import confusion_curve
from ecw.core.rules import ThresholdRule
from tests.api.helpers import core_dataset, load_synthetic


def _core(home: Path, sid: str, feature: str):  # type: ignore[no-untyped-def]
    ds, _ = core_dataset(home, sid)
    v = ds.feature(feature)
    d = resolve_direction(v.values, v.y)
    return v, d, confusion_curve(v.values, v.y, d.direction)


def _first_feature(client: TestClient) -> str:
    return str(client.get("/api/ranking").json()["rows"][0]["feature"])


def test_youden_threshold_equals_core(client: TestClient, home: Path) -> None:
    sid = load_synthetic(client)["session_id"]
    f = _first_feature(client)
    r = client.post("/api/threshold", json={"feature": f, "criterion": "youden"})
    assert r.status_code == 200, r.text
    b = r.json()
    v, d, c = _core(home, sid, f)
    ch = choose(ConfusionPoints.from_curve(c), CriterionSpec("youden"))
    t = float(c.thresholds[ch.index])
    assert b["index"] == ch.index and b["threshold"] == t
    assert b["rule"] == ThresholdRule.from_data(d.direction, t, v.values).text(f)
    tp, fp = int(c.tp[ch.index]), int(c.fp[ch.index])
    fn, tn = c.P - tp, c.N - fp
    assert b["confusion"]["counts"] == {"tp": tp, "fp": fp, "fn": fn, "tn": tn}
    assert b["confusion"]["row_pct"] == {
        "tp": tp / c.P,
        "fn": fn / c.P,
        "fp": fp / c.N,
        "tn": tn / c.N,
    }
    m = compute(tp, fp, fn, tn)
    cis = metric_cis(tp, fp, fn, tn)
    cards = {card["key"]: card for card in b["metrics"]}
    for key in ("tpr", "fpr", "precision", "mcc", "youden_j", "accuracy"):
        assert cards[key]["value"] == pytest.approx(float(m[key]), abs=0)
    for key, (lo, hi) in cis.items():
        assert cards[key]["ci"] == [lo, hi]
    assert b["sentence"] == operating_point_sentence(tp / c.P, fp / c.N)
    assert b["feasible"] is True and b["nearest_achievable"] is None
    assert b["part"] == "all data"
    assert "in_sample" in [w["key"] for w in b["warnings"]]


def test_unmet_constraint_reports_nearest(client: TestClient) -> None:
    # the highest value is a false event, so FPR = 0 is met only by calling nothing
    rows = ["label,x"] + [f"{i % 2},{i}" for i in range(80)] + ["0,1000"]
    r = client.post(
        "/api/dataset",
        params={"name": "u.csv"},
        content="\n".join(rows).encode(),
        headers={"content-type": "application/octet-stream"},
    )
    assert r.status_code == 200 and r.json()["analysis_allowed"], r.text
    b = client.post(
        "/api/threshold",
        json={
            "feature": "x",
            "criterion": "target_fpr",
            "params": {"alpha": 0.0},
            "direction_mode": "upper",
        },
    ).json()
    assert b["feasible"] is False and b["message"]
    assert b["nearest_achievable"] is not None
    assert {"index", "threshold", "tpr", "fpr"} <= set(b["nearest_achievable"])
    assert b["confusion"]["counts"]["tp"] == 0 and b["confusion"]["counts"]["fp"] == 0


def test_manual_value_snaps(client: TestClient, home: Path) -> None:
    sid = load_synthetic(client)["session_id"]
    f = _first_feature(client)
    v, d, c = _core(home, sid, f)
    target = float(np.median(v.values)) + 1e-7
    b = client.post(
        "/api/threshold", json={"feature": f, "criterion": "manual", "value": target}
    ).json()
    assert b["index"] == snap(c, target)
    b2 = client.post(
        "/api/threshold", json={"feature": f, "criterion": "manual", "index": 10**9}
    ).json()
    assert b2["index"] == len(c.thresholds) - 1


def test_drag_does_not_create_undo_entry_but_release_does(client: TestClient) -> None:
    load_synthetic(client)
    f = _first_feature(client)
    drag = client.post(
        "/api/threshold",
        json={"feature": f, "criterion": "manual", "index": 5, "commit": False},
    ).json()
    assert drag["revision"] == 0
    s = client.get("/api/session").json()
    assert s["can_undo"] is False
    rel = client.post(
        "/api/threshold",
        json={"feature": f, "criterion": "manual", "index": 5, "commit": True, "revision": 0},
    )
    assert rel.status_code == 200, rel.text
    assert rel.json()["revision"] == 1
    s = client.get("/api/session").json()
    assert s["can_undo"] is True and s["revision"] == 1


def test_commit_needs_current_revision(client: TestClient) -> None:
    load_synthetic(client)
    f = _first_feature(client)
    r = client.post(
        "/api/threshold",
        json={"feature": f, "criterion": "youden", "commit": True, "revision": 3},
    )
    assert r.status_code == 409


def test_committed_choice_is_remembered(client: TestClient) -> None:
    load_synthetic(client)
    f = _first_feature(client)
    client.post(
        "/api/threshold",
        json={"feature": f, "criterion": "manual", "index": 7, "commit": True, "revision": 0},
    )
    b = client.get("/api/threshold", params={"feature": f}).json()
    assert b["criterion"] == "manual" and b["index"] == 7


def test_unknown_criterion(client: TestClient) -> None:
    load_synthetic(client)
    r = client.post("/api/threshold", json={"feature": _first_feature(client), "criterion": "x"})
    assert r.status_code == 422
    assert "youden" in r.json()["error"]["action"]
