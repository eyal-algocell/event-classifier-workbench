"""A committed band is the feature's operating point everywhere (user ruling, 2026-11-28).

Expected values come from the stored upload rebuilt with core functions only (the split
from ecw.core.split, the rule from ecw.core.rules), never from the routes under test.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

import numpy as np
from fastapi.testclient import TestClient
from numpy.typing import NDArray

from ecw.core.metrics import compute
from ecw.core.rules import BandRule
from ecw.core.split import SplitConfig, SplitMode, split
from ecw.report.data import ReportOptions, build_report_data
from ecw.report.html import render_html
from ecw.report.json_report import classifier
from tests.api.helpers import core_dataset, load_synthetic
from tests.report.scenarios import request_for

F = "road_angle_deg"  # D04: true events sit in a middle range
SEED = 20261120


def _rev(c: TestClient) -> int:
    return int(c.get("/api/session").json()["revision"])


def _setup(client: TestClient, home: Path) -> tuple[Any, NDArray[np.int8]]:
    sid = load_synthetic(client, "D04")["session_id"]
    r = client.post("/api/split", json={"mode": "stratified", "confirm": True, "revision": 0})
    assert r.status_code == 200, r.text
    ds, _ = core_dataset(home, sid)
    parts = split(SplitConfig(SplitMode.STRATIFIED, 60, 20, 20, SEED), ds.y)
    return ds, parts.assignment


def _commit_band(client: TestClient, mode: str = "inside") -> dict[str, Any]:
    r = client.post(
        "/api/band",
        json={"feature": F, "mode": mode, "a": -0.9, "b": 0.9, "commit": True,
              "revision": _rev(client)},
    )  # fmt: skip
    assert r.status_code == 200, r.text
    out: dict[str, Any] = r.json()
    return out


def _counts(pred: NDArray[np.bool_], y: NDArray[np.int8]) -> dict[str, int]:
    tp = int((pred & (y == 1)).sum())
    fp = int((pred & (y != 1)).sum())
    return {"tp": tp, "fp": fp, "fn": int((y == 1).sum()) - tp, "tn": int((y != 1).sum()) - fp}


def _core_rule(ds: Any, part: NDArray[np.int8], band: dict[str, Any]) -> BandRule:
    j = ds.features.index(F)
    x = ds.X[part == 0, j]
    return BandRule.from_data(band["mode"], band["a"], band["b"], x[~np.isnan(x)])


def test_operating_point_route_follows_the_committed_form(client: TestClient, home: Path) -> None:
    ds, part = _setup(client, home)
    j = ds.features.index(F)
    t = client.get("/api/threshold", params={"feature": F}).json()
    op = client.get("/api/operating-point", params={"feature": F})
    assert op.status_code == 200, op.text
    assert op.json()["form"] == "threshold" and op.json()["rule"] == t["rule"]
    b = _commit_band(client)
    op = client.get("/api/operating-point", params={"feature": F}).json()
    rule = _core_rule(ds, part, b)
    assert op["form"] == "band" and op["mode"] == "inside"
    assert (op["a"], op["b"]) == (b["a"], b["b"])
    assert op["rule"] == rule.text(F)
    train = part == 0
    assert op["confusion"]["counts"] == _counts(rule.predict(ds.X[train, j]), ds.y[train])
    val = part == 1
    vc = _counts(rule.predict(ds.X[val, j]), ds.y[val])
    tpr = next(m for m in op["parts"]["Validation"] if m["key"] == "tpr")["value"]
    assert tpr == compute(vc["tp"], vc["fp"], vc["fn"], vc["tn"])["tpr"]
    # the threshold form is still there to look at; it is not the operating point
    assert client.get("/api/threshold", params={"feature": F}).json()["rule"] == t["rule"]


def test_test_evaluation_uses_the_band(client: TestClient, home: Path) -> None:
    ds, part = _setup(client, home)
    b = _commit_band(client, "outside")
    r = client.post(
        "/api/model/evaluate",
        json={"config_name": "band", "target": {"feature": F}, "revision": _rev(client)},
    )
    assert r.status_code == 200, r.text
    entry = client.get("/api/test-log").json()["entries"][-1]
    rule = _core_rule(ds, part, b)
    te = part == 2
    j = ds.features.index(F)
    assert entry["results"]["confusion"]["counts"] == _counts(rule.predict(ds.X[te, j]), ds.y[te])
    assert entry["config"]["rule"] == rule.text(F)
    assert entry["config"]["band"] == {"mode": "outside", "a": b["a"], "b": b["b"]}


def test_errors_use_the_band(client: TestClient, home: Path) -> None:
    ds, part = _setup(client, home)
    b = _commit_band(client)
    rule = _core_rule(ds, part, b)
    val = part == 1
    j = ds.features.index(F)
    want = _counts(rule.predict(ds.X[val, j]), ds.y[val])
    r = client.get("/api/errors", params={"target": f"feature:{F}", "part": "validation"})
    assert r.status_code == 200, r.text
    assert r.json()["counts"]["fp"] == want["fp"] and r.json()["counts"]["fn"] == want["fn"]


def test_uncertainty_is_computed_at_the_band(client: TestClient, home: Path) -> None:
    ds, part = _setup(client, home)
    b = _commit_band(client)
    rule = _core_rule(ds, part, b)
    train = part == 0
    j = ds.features.index(F)
    c = _counts(rule.predict(ds.X[train, j]), ds.y[train])
    u = client.post("/api/uncertainty", json={"target": {"feature": F}}).json()
    op = client.get("/api/operating-point", params={"feature": F}).json()
    assert u["point"] == op["point"]
    assert u["band"] == {"mode": "inside", "a": b["a"], "b": b["b"]}
    assert u["threshold"] is None
    assert u["fixed"]["tpr"]["estimate"] == compute(c["tp"], c["fp"], c["fn"], c["tn"])["tpr"]


def test_threshold_commit_replaces_the_band(client: TestClient, home: Path) -> None:
    _setup(client, home)
    _commit_band(client)
    r = client.post(
        "/api/threshold",
        json={"feature": F, "criterion": "youden", "commit": True, "revision": _rev(client)},
    )
    assert r.status_code == 200, r.text
    op = client.get("/api/operating-point", params={"feature": F}).json()
    assert op["form"] == "threshold" and op["rule"] == r.json()["rule"]


def test_clearing_the_band_restores_the_threshold_and_undoes(
    client: TestClient, home: Path
) -> None:
    _setup(client, home)
    t = client.post(
        "/api/threshold",
        json={"feature": F, "criterion": "target_fpr", "params": {"alpha": 0.2},
              "commit": True, "revision": _rev(client)},
    ).json()  # fmt: skip
    b = _commit_band(client)
    r = client.post("/api/band/clear", json={"feature": F, "revision": _rev(client)})
    assert r.status_code == 200, r.text
    op = client.get("/api/operating-point", params={"feature": F}).json()
    assert op["form"] == "threshold" and op["rule"] == t["rule"]  # the committed threshold
    assert client.post("/api/session/undo", json={"revision": _rev(client)}).status_code == 200
    op = client.get("/api/operating-point", params={"feature": F}).json()
    assert op["form"] == "band" and op["a"] == b["a"]
    # clearing a feature with no band changes nothing and says so
    client.post("/api/band/clear", json={"feature": F, "revision": _rev(client)})
    r = client.post("/api/band/clear", json={"feature": F, "revision": _rev(client)})
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_band"


def test_report_shows_the_band(client: TestClient, home: Path) -> None:
    ds, part = _setup(client, home)
    b = _commit_band(client)
    rule = _core_rule(ds, part, b)
    request = request_for(client)
    data = build_report_data(request, ReportOptions(), lambda: dt.datetime(2026, 11, 28))
    s = data.sections
    assert s["summary"]["recommended"]["rule"] == rule.text(F)  # type: ignore[index]
    op = s["operating_point"]
    assert op is not None and op["threshold"]["form"] == "band"
    assert op["criterion"] == "band"
    html = render_html(data)
    assert "With the band rule" in html
    assert html.count('class="band-edge"') == 2  # both edges drawn on the histogram
    d = classifier(request, data)
    assert d["kind"] == "band" and d["model"]["mode"] == "inside"
    assert d["criterion"] == {"name": "manual", "params": {}}
    assert d["validation_metrics"]["tpr"] == next(
        m["value"] for m in op["threshold"]["parts"]["Validation"] if m["key"] == "tpr"
    )


def test_report_headline_follows_an_evaluated_band(client: TestClient, home: Path) -> None:
    """Page 1 pairs Test numbers with the band they were evaluated for; clearing the band
    afterwards makes them stale, and the report says so."""
    from ecw.report.caveats import build_caveats

    ds, part = _setup(client, home)
    b = _commit_band(client)
    r = client.post(
        "/api/model/evaluate",
        json={"config_name": "band", "target": {"feature": F}, "revision": _rev(client)},
    )
    assert r.status_code == 200, r.text
    clock = lambda: dt.datetime(2026, 11, 28)  # noqa: E731
    data = build_report_data(request_for(client), ReportOptions(), clock)
    s = data.sections["summary"]
    assert s is not None and s["headline"]["current"] is True
    assert s["recommended"]["rule"] == _core_rule(ds, part, b).text(F)
    assert "changed_since_test" not in [c.key for c in build_caveats(data)]
    client.post("/api/band/clear", json={"feature": F, "revision": _rev(client)})
    data = build_report_data(request_for(client), ReportOptions(), clock)
    s = data.sections["summary"]
    assert s is not None and s["headline"]["current"] is False
    assert s["recommended"]["rule"] == _core_rule(ds, part, b).text(F)  # as evaluated
    assert [c.key for c in build_caveats(data)][0] == "changed_since_test"
    html = render_html(data)
    assert "Band stability" not in html  # the operating point is a threshold again


def test_band_report_names_band_stability(client: TestClient, home: Path) -> None:
    _setup(client, home)
    _commit_band(client)
    html = render_html(
        build_report_data(request_for(client), ReportOptions(), lambda: dt.datetime(2026, 11, 28))
    )
    assert "<h3>Band stability</h3>" in html and "<h3>Threshold stability</h3>" not in html


def test_band_warnings_match_the_threshold_form(client: TestClient) -> None:
    """The same data gives the same data-level warnings whichever form is in use
    (D05: rare true events, so accuracy is misleading)."""
    load_synthetic(client, "D05")
    f = client.get("/api/ranking").json()["rows"][0]["feature"]
    t = client.get("/api/threshold", params={"feature": f}).json()
    b = client.post("/api/band", json={"feature": f, "mode": "outside", "a": 0.0, "b": 0.5})
    keys = {w["key"] for w in t["warnings"]}
    assert "accuracy_trap" in keys
    assert {w["key"] for w in b.json()["warnings"]} >= keys - {"small_counts"}
