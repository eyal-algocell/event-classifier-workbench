"""M10-T02: report data model (REQ-11-01, REQ-11.2-01..10 content, REQ-14.7-01).

Expected values come from the public API for the same session: the report must carry
the very numbers the screens show, and must not recompute what is already cached.
"""

from __future__ import annotations

import datetime as dt
import json
from html import escape as html_escape
from typing import Any

import pytest
from fastapi.testclient import TestClient

from ecw import __version__
from ecw.report.data import SECTION_KEYS, ReportOptions, build_report_data
from ecw.report.html import render_html
from tests.report.scenarios import request_for, standard

CLOCK = dt.datetime(2026, 11, 27, 9, 30, tzinfo=dt.UTC)


def _json(v: Any) -> Any:
    return json.loads(json.dumps(v))


def _build(client: TestClient, **opts: Any) -> Any:
    return build_report_data(request_for(client), ReportOptions(**opts), lambda: CLOCK)


def test_section_contents(client: TestClient) -> None:
    a = standard(client, "D07", n_model_features=2)
    r = _build(client, author="A. Engineer")
    assert (
        list(r.sections)
        == list(SECTION_KEYS)
        == [
            "summary",
            "data",
            "split",
            "screening",
            "operating_point",
            "models",
            "errors",
            "test_log",
            "glossary",
            "reproducibility",
        ]
    )
    s = r.sections
    assert set(s["summary"]) >= {
        "verdict",
        "recommended",
        "headline",
        "caveats",
        "dataset",
        "date",
        "author",
    }
    assert s["summary"]["date"] == CLOCK.isoformat() and s["summary"]["author"] == "A. Engineer"
    assert s["summary"]["dataset"] == "D07"
    assert set(s["data"]) >= {
        "file_name",
        "sha256",
        "rows",
        "class_counts",
        "mapping",
        "handling",
        "warnings",
    }
    assert len(s["data"]["sha256"]) == 64
    assert set(s["split"]) >= {"mode", "proportions", "seed", "parts", "checks"}
    assert set(s["screening"]) >= {"rows", "roc"}
    assert set(s["operating_point"]) >= {
        "feature",
        "criterion",
        "params",
        "threshold",
        "distribution",
        "roc",
        "uncertainty",
    }
    assert set(s["models"]) >= {"models", "comparison"}
    assert set(s["errors"]) >= {"target", "counts", "most_confident", "slices"}
    assert set(s["test_log"]) == {"entries"}
    assert set(s["reproducibility"]) >= {"app_version", "libraries", "seed", "settings", "sha256"}
    assert a.model is not None


def test_numbers_are_the_api_numbers(client: TestClient) -> None:
    a = standard(client, "D07", n_model_features=2)
    r = _build(client)
    s = r.sections
    ranking = client.get("/api/ranking").json()
    assert _json(s["screening"]["rows"]) == ranking["rows"][:10]
    top3 = [row["feature"] for row in ranking["rows"] if not row.get("excluded")][:3]
    assert list(s["screening"]["roc"]) == top3
    roc = client.post("/api/roc", json={"feature": top3[0]}).json()
    assert _json(s["screening"]["roc"][top3[0]]) == roc
    t = client.get("/api/threshold", params={"feature": a.feature}).json()
    assert _json(s["operating_point"]["threshold"]) == t
    assert s["operating_point"]["criterion"] == "target_fpr"
    assert s["operating_point"]["params"] == {"alpha": 0.01}
    assert _json(s["models"]["models"]) == client.get("/api/models").json()["models"]
    assert _json(s["test_log"]["entries"]) == client.get("/api/test-log").json()["entries"]
    split = client.post(
        "/api/split", json={"mode": "stratified", "proportions": [60, 20, 20], "preview": True}
    ).json()
    assert _json(s["split"]["parts"]) == split["parts"]
    assert _json(s["split"]["checks"]) == split["checks"]
    assert s["reproducibility"]["app_version"] == __version__
    assert s["reproducibility"]["settings"] == client.get("/api/session").json()["config"]


def test_bootstrap_intervals_are_at_b_2000(client: TestClient) -> None:
    standard(client, "D07", n_model_features=2)
    r = _build(client)
    u = r.sections["operating_point"]["uncertainty"]
    assert u["B"] == 2000
    assert set(u) >= {"fixed", "curve", "roc_band", "stability", "threshold"}


def test_cached_results_are_not_recomputed(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    standard(client, "D07", n_model_features=2)
    _build(client)  # first build fills every cache the report needs (B = 2,000 included)
    import ecw.api.routes.models as models_route
    import ecw.api.routes.single as single_route
    import ecw.api.routes.uncertainty as unc_route

    calls: list[str] = []

    def spy(name: str, fn: Any) -> Any:
        def wrapped(*args: Any, **kwargs: Any) -> Any:
            calls.append(name)
            return fn(*args, **kwargs)

        return wrapped

    monkeypatch.setattr(single_route, "rank_features", spy("rank", single_route.rank_features))
    monkeypatch.setattr(models_route, "compare", spy("compare", models_route.compare))
    monkeypatch.setattr(unc_route, "curve_cis", spy("curve_cis", unc_route.curve_cis))
    monkeypatch.setattr(unc_route, "roc_band", spy("roc_band", unc_route.roc_band))
    _build(client)
    assert calls == []


def test_summary_without_a_test_evaluation(client: TestClient) -> None:
    standard(client, "D07", n_model_features=2, evaluate=False)
    s = _build(client).sections["summary"]
    assert s["headline"] == {"evaluated": False, "text": "not evaluated on test"}


def test_summary_headline_is_the_logged_test_result(client: TestClient) -> None:
    a = standard(client, "D07", n_model_features=2)
    s = _build(client).sections["summary"]
    entry = client.get("/api/test-log").json()["entries"][-1]
    assert s["headline"]["evaluated"] is True
    assert _json(s["headline"]["metrics"]) == entry["results"]["metrics"]
    assert s["recommended"]["kind"] == "model" and s["recommended"]["id"] == a.model
    m = next(m for m in client.get("/api/models").json()["models"] if m["id"] == a.model)
    assert s["recommended"]["rule"].startswith(m["formula"])


def test_no_models_section_without_a_fitted_model(client: TestClient) -> None:
    standard(client, "D07", model=False)
    r = _build(client)
    assert r.sections["models"] is None
    assert r.sections["summary"]["recommended"]["kind"] == "feature"
    rec = r.sections["summary"]["recommended"]
    t = client.get("/api/threshold", params={"feature": rec["id"]}).json()
    assert rec["rule"] == t["rule"]


def test_glossary_lists_only_metrics_used_with_catalog_texts(client: TestClient) -> None:
    standard(client, "D07", n_model_features=2)
    r = _build(client)
    g = r.sections["glossary"]["entries"]
    catalog = client.get("/api/catalog").json()
    assert g and all(e["key"] in catalog for e in g)
    for e in g:
        assert e["meaning"] == catalog[e["key"]]["meaning"]
    assert {"auc", "tpr", "fpr"} <= {e["key"] for e in g}
    assert "brier" not in {e["key"] for e in g}  # in the catalog, never reported


def test_libraries_and_hash(client: TestClient) -> None:
    standard(client, "D07", n_model_features=2)
    rp = _build(client).sections["reproducibility"]
    assert {"numpy", "scipy", "pandas", "scikit-learn", "fastapi"} <= set(rp["libraries"])
    assert rp["sha256"] == _build(client).sections["data"]["sha256"]


def test_report_renders_with_non_linear_models(client: TestClient) -> None:
    """A decision tree (and a rule) has no formula: the report shows its rule instead of
    crashing (found by driving the API end to end with the agent client)."""
    a = standard(client, "D07", n_model_features=2)
    ranked = [r["feature"] for r in client.get("/api/ranking").json()["rows"]]
    rev = client.get("/api/session").json()["revision"]
    tree = client.post(
        "/api/model/fit",
        json={"family": "tree", "features": ranked[:2], "revision": rev},
    )
    assert tree.status_code == 200, tree.text
    request = request_for(client)
    data = build_report_data(request, ReportOptions(), lambda: CLOCK)
    html = render_html(data)
    rule = next(m for m in data.sections["models"]["models"] if m["family"] == "tree")["rule"]
    assert html_escape(rule) in html
    assert a.model in html
