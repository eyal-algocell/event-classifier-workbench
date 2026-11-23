"""M8-T11: errors, slices, two-feature endpoints (REQ-9.3-01, REQ-9.3-05, REQ-9.4-02,
REQ-8.7-01)."""

from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Any

import numpy as np
from fastapi.testclient import TestClient

from ecw.core.errors import error_table
from ecw.core.rules import ThresholdRule
from ecw.core.slices import FeatureQuantiles, slice_table
from ecw.core.split import SplitConfig, SplitMode, split
from tests.api.helpers import core_dataset, load_synthetic, same

SEED = 20261120


def _core_fields(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Error rows without the UI's contribution bars (tested in test_combine_extras)."""
    return [{k: v for k, v in r.items() if not k.startswith("contributions")} for r in rows]


def _setup(client: TestClient, dataset: str = "D07") -> tuple[str, list[str]]:
    sid = load_synthetic(client, dataset)["session_id"]
    client.post("/api/split", json={"mode": "stratified", "confirm": True, "revision": 0})
    feats = [r["feature"] for r in client.get("/api/ranking").json()["rows"]]
    return sid, feats


def _rev(client: TestClient) -> int:
    return int(client.get("/api/session").json()["revision"])


def _core_rule(client: TestClient, f: str) -> tuple[ThresholdRule, dict[str, Any]]:
    t = client.get("/api/threshold", params={"feature": f}).json()
    return ThresholdRule(t["direction"], float(t["threshold"])), t


def test_errors_page_equals_core(client: TestClient, home: Path) -> None:
    sid, feats = _setup(client)
    f = feats[0]
    r = client.get(
        "/api/errors",
        params={
            "target": f"feature:{f}",
            "part": "validation",
            "tab": "fp",
            "offset": 0,
            "limit": 5,
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    ds, _ = core_dataset(home, sid)
    sp = split(SplitConfig(SplitMode.STRATIFIED, 60, 20, 20, SEED), ds.y)
    tr, va = sp.mask(0), sp.mask(1)
    rule, _ = _core_rule(client, f)
    j = ds.features.index(f)
    std = float(np.nanstd(ds.X[tr, j]))
    core = error_table(
        rule, ds.X[va], ds.y[va], ds.row_ids[va], list(ds.features), train_std=std, feature=f
    )
    assert body["total"] == len(core.tabs["fp"])
    assert same(_core_fields(body["rows"]), core.tabs["fp"][:5])
    assert body["columns"] == core.columns
    page2 = client.get(
        "/api/errors",
        params={
            "target": f"feature:{f}",
            "part": "validation",
            "tab": "fp",
            "offset": 5,
            "limit": 5,
        },
    ).json()
    assert same(_core_fields(page2["rows"]), core.tabs["fp"][5:10])


def test_errors_csv_streams_with_disposition(client: TestClient) -> None:
    _, feats = _setup(client)
    r = client.get(
        "/api/errors.csv",
        params={"target": f"feature:{feats[0]}", "part": "validation", "tab": "all"},
    )
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"]
    assert r.content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(r.content[3:].decode("utf-8"))))
    page = client.get(
        "/api/errors", params={"target": f"feature:{feats[0]}", "part": "validation", "tab": "all"}
    ).json()
    assert len(rows) - 1 == page["total"]


def test_errors_test_part_locked_until_evaluated(client: TestClient) -> None:
    _, feats = _setup(client)
    client.post(
        "/api/model/fit",
        json={
            "family": "logistic",
            "features": feats[:2],
            "settings": {"C": 1.0},
            "revision": _rev(client),
        },
    )
    q = {"target": "model:m1", "part": "test", "tab": "all"}
    assert client.get("/api/errors", params=q).status_code == 423
    client.post(
        "/api/model/evaluate",
        json={"config_name": "lr", "target": {"model": "m1"}, "revision": _rev(client)},
    )
    r = client.get("/api/errors", params=q)
    assert r.status_code == 200, r.text
    assert r.json()["part"] == "test"


def test_slices_equal_core(client: TestClient, home: Path) -> None:
    sid, feats = _setup(client)
    f = feats[0]
    body = client.get(
        "/api/slices", params={"target": f"feature:{f}", "feature": feats[1], "part": "validation"}
    ).json()
    ds, _ = core_dataset(home, sid)
    sp = split(SplitConfig(SplitMode.STRATIFIED, 60, 20, 20, SEED), ds.y)
    va = sp.mask(1)
    rule, _ = _core_rule(client, f)
    pred = rule.predict(ds.X[va, ds.features.index(f)])
    core = slice_table(FeatureQuantiles(feats[1]), ds.X[va], list(ds.features), ds.y[va], pred)
    assert same(body["slices"], core)


def test_two_feature_view_equals_core(client: TestClient, home: Path) -> None:
    sid, feats = _setup(client)
    client.post(
        "/api/model/fit",
        json={
            "family": "logistic",
            "features": feats[:2],
            "settings": {"C": 1.0},
            "revision": _rev(client),
        },
    )
    body = client.get(
        "/api/two-feature", params={"model": "m1", "x": feats[0], "y": feats[1]}
    ).json()
    assert body["boundary"]["kind"] in ("line", "contour")
    assert body["x"] == feats[0] and body["y"] == feats[1]
    assert body["points"] is not None


def test_manual_line_joins_comparison(client: TestClient) -> None:
    _, feats = _setup(client)
    r = client.post(
        "/api/two-feature/manual",
        json={
            "kind": "line",
            "x": feats[0],
            "y": feats[1],
            "p1": [0.0, 0.0],
            "p2": [1.0, 1.0],
            "positive_side": [1.0, 0.0],
            "revision": _rev(client),
        },
    )
    assert r.status_code == 200, r.text
    mid = r.json()["id"]
    names = [row["name"] for row in client.get("/api/models").json()["comparison"]["rows"]]
    assert any(n.startswith(mid) for n in names)


def test_manual_rule(client: TestClient) -> None:
    _, feats = _setup(client)
    r = client.post(
        "/api/two-feature/manual",
        json={
            "kind": "rule",
            "x": feats[0],
            "y": feats[1],
            "op1": ">",
            "t1": 0.0,
            "op2": ">",
            "t2": 0.0,
            "combine": "AND",
            "revision": _rev(client),
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["rule"].startswith("IF ")


def test_unknown_target(client: TestClient) -> None:
    _setup(client)
    assert client.get("/api/errors", params={"target": "model:m9"}).status_code == 404
    assert client.get("/api/errors", params={"target": "bogus"}).status_code == 422


def test_two_feature_view_uses_train_and_validation_never_test(client: TestClient) -> None:
    _, feats = _setup(client, "D17")
    rev = client.get("/api/session").json()["revision"]
    client.post(
        "/api/model/fit",
        json={"family": "logistic", "features": feats[:2], "settings": {"C": 1.0}, "revision": rev},
    )
    body = client.get(
        "/api/two-feature", params={"model": "m1", "x": feats[0], "y": feats[1]}
    ).json()
    assert body["part"] == "Train and Validation"
    assert body["points"] is None and body["density"] is not None  # 6,400 rows: contours
