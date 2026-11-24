"""M9 API additions for Combine: L1 path, forward stepwise, rule models, feature limit."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from ecw.core.models.logistic import fit_logistic  # noqa: F401  (imported for parity)
from ecw.core.preprocess import Preprocessor
from ecw.core.selection import forward_stepwise, l1_path
from ecw.core.split import SplitConfig, SplitMode, split
from tests.api.helpers import core_dataset, load_synthetic, same

SEED = 20261120


def _setup(client: TestClient, ds: str = "D07") -> str:
    sid = load_synthetic(client, ds)["session_id"]
    client.post("/api/split", json={"mode": "stratified", "confirm": True, "revision": 0})
    return str(sid)


def _parts(home: Path, sid: str):  # type: ignore[no-untyped-def]
    ds, _ = core_dataset(home, sid)
    res = split(SplitConfig(SplitMode.STRATIFIED, 60, 20, 20, SEED), ds.y)
    return ds, res.mask(0), res.mask(1)


def test_l1_path_equals_core(client: TestClient, home: Path) -> None:
    sid = _setup(client, "D17")
    feats = [r["feature"] for r in client.get("/api/ranking").json()["rows"] if not r["excluded"]]
    r = client.post("/api/selection/l1", json={"features": feats})
    assert r.status_code == 200, r.text
    ds, tr, va = _parts(home, sid)
    cols = [ds.features.index(f) for f in feats]
    pre = Preprocessor.fit(ds.X[tr][:, cols], feats)
    core = l1_path(
        pre.transform(ds.X[tr][:, cols]),
        ds.y[tr],
        pre.transform(ds.X[va][:, cols]),
        ds.y[va],
        feats,
        seed=SEED,
    )
    assert same(r.json()["path"], core)


def test_stepwise_equals_core(client: TestClient, home: Path) -> None:
    sid = _setup(client)
    r = client.post("/api/selection/stepwise", json={})
    assert r.status_code == 200, r.text
    ds, tr, va = _parts(home, sid)
    core = forward_stepwise(
        ds.X[tr], ds.y[tr], ds.X[va], ds.y[va], list(ds.features), target_fpr=None, seed=SEED
    )
    assert r.json()["selected"] == core.selected
    assert same(r.json()["trace"], core.trace)


def test_fit_refuses_more_than_five_features(client: TestClient) -> None:
    _setup(client, "D17")
    feats = [r["feature"] for r in client.get("/api/ranking").json()["rows"] if not r["excluded"]]
    rev = client.get("/api/session").json()["revision"]
    body = {"family": "logistic", "features": feats[:6], "revision": rev}
    r = client.post("/api/model/fit", json=body)
    assert r.status_code == 422 and r.json()["error"]["code"] == "too_many_features"


def test_rule_model_family(client: TestClient) -> None:
    _setup(client)
    rev = client.get("/api/session").json()["revision"]
    rule = "IF f1 > 0.5 AND f2 > 0 THEN true"
    r = client.post(
        "/api/model/fit",
        json={
            "family": "rules",
            "features": ["f1", "f2"],
            "settings": {"rule": rule},
            "revision": rev,
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["rule"] == "IF f1 > 0.5 AND f2 > 0 THEN true"
    bad = client.post(
        "/api/model/fit",
        json={
            "family": "rules",
            "features": ["f1"],
            "settings": {"rule": "nonsense"},
            "revision": rev + 1,
        },
    )
    assert bad.status_code == 422


def test_selection_needs_split(client: TestClient) -> None:
    load_synthetic(client, "D07")
    assert client.post("/api/selection/l1", json={}).status_code == 409
