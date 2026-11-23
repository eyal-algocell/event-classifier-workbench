"""M8-T09: model fit and evaluate endpoints (REQ-3-13, REQ-7.4-01, REQ-10.2-08)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from ecw.core.criteria import CriterionSpec
from ecw.core.export import load_definition
from ecw.core.models.fitted import fit_and_freeze
from ecw.core.roc import auc, confusion_curve
from ecw.core.split import SplitConfig, SplitMode, split
from tests.api.helpers import core_dataset, load_synthetic


def _setup(client: TestClient, dataset: str = "D07") -> tuple[str, list[str]]:
    sid = load_synthetic(client, dataset)["session_id"]
    r = client.post(
        "/api/split",
        json={"mode": "stratified", "proportions": [60, 20, 20], "confirm": True, "revision": 0},
    )
    assert r.status_code == 200, r.text
    feats = [row["feature"] for row in client.get("/api/ranking").json()["rows"]]
    return sid, feats


def _rev(client: TestClient) -> int:
    return int(client.get("/api/session").json()["revision"])


def _fit(client: TestClient, **body: Any) -> Any:
    body.setdefault("revision", _rev(client))
    return client.post("/api/model/fit", json=body)


def test_fit_logistic_summary_equals_core(client: TestClient, home: Path) -> None:
    sid, feats = _setup(client)
    r = _fit(client, family="logistic", features=feats[:2], settings={"C": 1.0})
    assert r.status_code == 200, r.text
    m = r.json()
    ds, _ = core_dataset(home, sid)
    res = split(SplitConfig(SplitMode.STRATIFIED, 60, 20, 20, 20261120), ds.y)
    cols = [ds.features.index(f) for f in feats[:2]]
    tr, va = res.mask(0), res.mask(1)
    fm = fit_and_freeze(
        "logistic",
        ds.X[tr][:, cols],
        ds.y[tr],
        ds.X[va][:, cols],
        ds.y[va],
        feats[:2],
        CriterionSpec("youden"),
        seed=20261120,
        settings={"C": 1.0},
    )
    assert m["threshold"] == fm.model.threshold
    assert m["intercept"] == fm.model.intercept
    assert [t["coef"] for t in m["terms"]] == [t.coef for t in fm.model.terms]
    s = fm.model.score(ds.X[va][:, cols])
    assert m["validation"]["auc"] == auc(confusion_curve(s, ds.y[va], "upper"))
    assert m["formula"].startswith("score = ")
    assert m["id"] == "m1" and m["revision"] == _rev(client)


def _numbers(v: Any) -> list[float]:
    if isinstance(v, bool) or v is None or isinstance(v, str):
        return []
    if isinstance(v, (int, float)):
        return [float(v)]
    if isinstance(v, dict):
        return [x for w in v.values() for x in _numbers(w)]
    if isinstance(v, list):
        return [x for w in v for x in _numbers(w)]
    return []


def test_fit_response_has_no_test_numbers(client: TestClient, home: Path) -> None:
    sid, feats = _setup(client)
    m = _fit(client, family="logistic", features=feats[:2], settings={"C": 1.0}).json()
    ds, _ = core_dataset(home, sid)
    res = split(SplitConfig(SplitMode.STRATIFIED, 60, 20, 20, 20261120), ds.y)
    te = res.mask(2)
    cols = [ds.features.index(f) for f in feats[:2]]
    from ecw.core.deploy import LinearModel, Term
    from ecw.core.preprocess import Transform

    model = LinearModel(
        tuple(feats[:2]),
        {f: Transform.from_json(m["transforms"][f]) for f in feats[:2]},
        {f: float(v) for f, v in m["medians"].items()},
        tuple(Term(t["kind"], tuple(t["features"]), t["coef"]) for t in m["terms"]),
        m["intercept"],
        m["threshold"],
    )
    s = model.score(ds.X[te][:, cols])
    p = s >= model.threshold
    yt = ds.y[te]
    secret = {
        auc(confusion_curve(s, yt, "upper")),
        float(p[yt == 1].mean()),
        float(p[yt == 0].mean()),
    }
    models = client.get("/api/models").json()
    curves = models["comparison"].pop("roc")
    found = set(_numbers(m)) | set(_numbers(models))
    assert not (secret & found)
    # the overlaid ROC curves are Validation curves: every FPR is a count over Validation
    n_neg_val = int((ds.y[res.mask(1)] == 0).sum())
    for c in curves.values():
        assert all(abs(v * n_neg_val - round(v * n_neg_val)) < 1e-9 for v in c["fpr"])


def test_tree_family(client: TestClient) -> None:
    _, feats = _setup(client, "D09")
    m = _fit(client, family="tree", features=feats, settings={"depth": 2}).json()
    assert m["family"] == "tree" and m["rule"].startswith("IF ")
    assert 0.0 <= m["validation"]["auc"] <= 1.0


def test_fit_requires_split(client: TestClient) -> None:
    load_synthetic(client, "D07")
    r = client.post(
        "/api/model/fit", json={"family": "logistic", "features": ["f1"], "revision": 0}
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_split"


def test_fit_unknown_family_and_feature(client: TestClient) -> None:
    _, feats = _setup(client)
    assert _fit(client, family="svm", features=feats[:1]).status_code == 422
    assert _fit(client, family="logistic", features=["nope"]).status_code == 404


def test_models_listed_in_comparison(client: TestClient) -> None:
    _, feats = _setup(client)
    _fit(client, family="logistic", features=feats[:2], settings={"C": 1.0})
    body = client.get("/api/models").json()
    assert [m["id"] for m in body["models"]] == ["m1"]
    names = [r["name"] for r in body["comparison"]["rows"]]
    assert names[0] == body["comparison"]["baseline"] and "m1" in names[1]
    assert body["comparison"]["part"] == "Validation"


def test_evaluate_requires_name_and_logs(client: TestClient) -> None:
    _, feats = _setup(client)
    _fit(client, family="logistic", features=feats[:2], settings={"C": 1.0})
    r = client.post(
        "/api/model/evaluate",
        json={"config_name": "  ", "target": {"model": "m1"}, "revision": _rev(client)},
    )
    assert r.status_code == 422
    r = client.post(
        "/api/model/evaluate",
        json={"config_name": "LR two", "target": {"model": "m1"}, "revision": _rev(client)},
    )
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["evaluation_count"] == 1 and out["warning"] is None
    assert {"tpr", "fpr"} <= {c["key"] for c in out["results"]["metrics"]}
    r2 = client.post(
        "/api/model/evaluate",
        json={"config_name": "LR two", "target": {"model": "m1"}, "revision": _rev(client)},
    ).json()
    assert r2["evaluation_count"] == 2 and r2["warning"]
    log = client.get("/api/test-log").json()["entries"]
    assert [e["n"] for e in log] == [1, 2] and log[0]["config_name"] == "LR two"
    assert log[0]["split_version"] == 1
    assert "test_reused" in log[1]["results"]["warnings"]


def test_evaluate_single_feature_threshold(client: TestClient) -> None:
    _, feats = _setup(client)
    client.post(
        "/api/threshold",
        json={"feature": feats[0], "criterion": "youden", "commit": True, "revision": _rev(client)},
    )
    r = client.post(
        "/api/model/evaluate",
        json={
            "config_name": "best feature",
            "target": {"feature": feats[0]},
            "revision": _rev(client),
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["results"]["target"] == {"feature": feats[0]}


def test_export_json_and_python(client: TestClient, home: Path) -> None:
    sid, feats = _setup(client)
    _fit(client, family="logistic", features=feats[:2], settings={"C": 1.0})
    d = client.get("/api/model/m1/export", params={"format": "json"}).json()
    model = load_definition(d)
    assert d["split_version"] == 1 and d["features"] == feats[:2]
    py = client.get("/api/model/m1/export", params={"format": "python"})
    assert py.status_code == 200 and "def " in py.text
    assert py.headers["content-type"].startswith("text/plain")
    ns: dict[str, Any] = {}
    exec(py.text, ns)  # noqa: S102 - the generated snippet under test
    ds, _ = core_dataset(home, sid)
    for i in range(50):
        row = ds.X[i, [ds.features.index(f) for f in feats[:2]]]
        values = dict(zip(feats[:2], map(float, row), strict=True))
        assert bool(ns["predict"](values)) == bool(model.predict(row[None, :])[0])


def test_export_unknown_model(client: TestClient) -> None:
    _setup(client)
    assert client.get("/api/model/m9/export").status_code == 404


def test_log_out_of_domain_on_validation_is_noted(client: TestClient, home: Path) -> None:
    """M9 (open from M6): Validation values outside a log transform are read as missing;
    the model summary says how many, counted here from the stored data directly."""
    import numpy as np

    sid, feats = _setup(client, "D17")  # many features: one has its minimum outside Train
    ds, _ = core_dataset(home, sid)
    res = split(SplitConfig(SplitMode.STRATIFIED, 60, 20, 20, 20261120), ds.y)
    tr, va = res.mask(0), res.mask(1)
    # a feature whose Validation minimum lies below its Train minimum
    pick = None
    for f in feats:
        x = ds.X[:, ds.features.index(f)]
        if np.nanmin(x[va]) < np.nanmin(x[tr]):
            pick = f
            break
    assert pick is not None
    x = ds.X[:, ds.features.index(pick)]
    c = float(-np.nanmin(x[tr]) + 1e-6)  # just valid on Train
    xv = x[va]
    want = int(((~np.isnan(xv)) & (xv + c <= 0)).sum())
    assert want > 0
    other = next(f for f in feats if f != pick)
    r = _fit(
        client,
        family="logistic",
        features=[pick, other],
        settings={"C": 1.0, "preprocess": {"transforms": {pick: ["log", {"c": c}]}}},
    )
    assert r.status_code == 200, r.text
    m = client.get("/api/models").json()["models"][0]
    w = next(w for w in m["warnings"] if w["key"] == "log_out_of_domain")
    assert w["details"] == {"part": "Validation", "counts": {pick: want}}
    assert pick in w["text"] and "treated as missing" in w["text"]
    # the logged Test evaluation carries the Test count (absent when there is none)
    xt = x[res.mask(2)]
    want_test = int(((~np.isnan(xt)) & (xt + c <= 0)).sum())
    ev = client.post(
        "/api/model/evaluate",
        json={"config_name": "log model", "target": {"model": m["id"]}, "revision": _rev(client)},
    ).json()
    got = ev["results"].get("out_of_domain", {})
    assert got == ({pick: want_test} if want_test else {})
    assert ("log_out_of_domain" in ev["results"].get("warnings", [])) == bool(want_test)
