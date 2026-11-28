"""Regression tests for the independent M10 review's findings.

Expected values come from the public API (or, for the uploaded file, from the file the
test writes itself).
"""

from __future__ import annotations

import datetime as dt
import time
from pathlib import Path
from typing import Any

import numpy as np
from fastapi.testclient import TestClient

from ecw.report.caveats import build_caveats
from ecw.report.data import ReportOptions, build_report_data
from ecw.report.html import render_html
from tests.report.scenarios import ok, request_for, rev, standard

CLOCK = dt.datetime(2026, 11, 28, tzinfo=dt.UTC)
SECTIONS = ["summary", "data", "split", "screening", "operating_point", "models", "errors",
            "test_log", "glossary", "reproducibility"]  # fmt: skip


def _data(client: TestClient) -> Any:
    return build_report_data(request_for(client), ReportOptions(), lambda: CLOCK)


def _task(client: TestClient, tid: str, timeout: float = 240.0) -> dict[str, Any]:
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        s: dict[str, Any] = client.get(f"/api/tasks/{tid}").json()
        if s["status"] in ("done", "failed", "cancelled"):
            return s
        time.sleep(0.2)
    raise AssertionError("task did not finish")


def _commit(client: TestClient, feature: str, alpha: float) -> None:
    ok(
        client.post(
            "/api/threshold",
            json={
                "feature": feature,
                "criterion": "target_fpr",
                "params": {"alpha": alpha},
                "commit": True,
                "revision": rev(client),
            },
        )
    )


def test_label_values_with_a_dot(client: TestClient) -> None:
    """Finding 1: label values such as 1.0 / 0.0 broke the report's number paths."""
    rng = np.random.default_rng(20261128)
    y = rng.integers(0, 2, 400)
    x = rng.normal(y * 1.5, 1.0)
    z = rng.normal(0.0, 1.0, 400)
    lines = [
        "label,x,z",
        *(f"{float(a):.1f},{b:.6f},{c:.6f}" for a, b, c in zip(y, x, z, strict=True)),
    ]
    r = client.post(
        "/api/dataset",
        params={"name": "dotted.csv"},
        content="\n".join(lines).encode(),
        headers={"content-type": "application/octet-stream"},
    )
    assert r.status_code == 200, r.text
    _commit(client, "x", 0.1)
    html = client.post("/api/report", json={"format": "html", "sections": SECTIONS})
    assert html.status_code == 200, html.text
    counts = client.get("/api/dataset").json()["label_counts"]
    assert set(counts) == {"1.0", "0.0"}
    for i, (value, n) in enumerate(counts.items()):
        assert f'data-num-key="data.class_counts.{i}.count"' in html.text
        assert f"{value}" in html.text and f"{n:,}" in html.text


def test_band_only_commit_does_not_break_the_report(client: TestClient) -> None:
    """Finding 2: a band committed without a threshold raised KeyError('criterion')."""
    ok(client.post("/api/dataset/synthetic", json={"id": "D04"}))
    f = "road_angle_deg"
    ok(
        client.post(
            "/api/band",
            json={"feature": f, "mode": "inside", "a": -0.9, "b": 0.9, "commit": True,
                  "revision": rev(client)},
        )
    )  # fmt: skip
    assert client.get("/api/threshold", params={"feature": f}).status_code == 200
    r = client.post("/api/uncertainty", json={"target": {"feature": f}})
    assert r.status_code == 200, r.text
    html = client.post("/api/report", json={"format": "html", "sections": SECTIONS})
    assert html.status_code == 200, html.text


def test_retuned_rule_after_test_is_flagged(client: TestClient) -> None:
    """Finding 3: page 1 paired Test numbers with a rule changed after the evaluation."""
    a = standard(client, "D07", model=False)
    evaluated = client.get("/api/test-log").json()["entries"][-1]["config"]["rule"]
    data = _data(client)
    assert data.sections["summary"]["headline"]["current"] is True
    assert "changed_since_test" not in [c.key for c in build_caveats(data)]
    _commit(client, a.feature, 0.05)
    now = client.get("/api/threshold", params={"feature": a.feature}).json()["rule"]
    assert now != evaluated
    data = _data(client)
    s = data.sections["summary"]
    assert s["headline"]["current"] is False
    assert s["recommended"]["rule"] == evaluated  # the rule the Test numbers belong to
    assert [c.key for c in build_caveats(data)][0] == "changed_since_test"


def test_operating_point_feature_beyond_the_top_ten(client: TestClient) -> None:
    """Finding 4: a committed feature ranked 11th or lower was replaced by the first one."""
    ok(client.post("/api/dataset/synthetic", json={"id": "D17"}))
    rows = client.get("/api/ranking").json()["rows"]
    usable = [r["feature"] for r in rows if not r.get("excluded")]
    assert len(usable) > 12
    f = usable[12]
    _commit(client, f, 0.1)
    s = _data(client).sections
    assert s["operating_point"]["feature"] == f
    assert s["summary"]["recommended"]["id"] == f


def test_report_job_fails_if_the_session_changes(client: TestClient) -> None:
    """Finding 5: a queued report job read whichever session was active when it ran."""
    a = standard(client, "D17", model=False, evaluate=False)
    busy = client.post("/api/uncertainty", json={"target": {"feature": a.feature}, "refine": True})
    assert busy.status_code == 202  # the single worker is busy for a few seconds
    r = client.post("/api/report", json={"format": "preview", "sections": SECTIONS})
    assert r.status_code == 202
    _commit(client, a.feature, 0.05)  # a new revision before the job runs
    s = _task(client, r.json()["task_id"])
    assert s["status"] == "failed", s
    assert s["action"] == "Export the report again"


def test_pdf_is_removed_after_its_download(client: TestClient) -> None:
    """Finding 6: every exported PDF stayed in the session folder."""
    standard(client, "D07", n_model_features=2)
    r = client.post("/api/report", json={"format": "pdf", "sections": SECTIONS})
    s = _task(client, r.json()["task_id"])
    assert s["status"] == "done", s
    token = s["result"]["file"]
    sid = client.get("/api/session").json()["session_id"]
    folder = Path(client.app.state.workspace.store.root) / sid / "reports"  # type: ignore[attr-defined]
    assert (folder / token).is_file()
    assert client.get(f"/api/report/file/{token}").status_code == 200
    assert not (folder / token).exists()
    assert client.get(f"/api/report/file/{token}").status_code == 404
    assert list(folder.glob("*.pdf")) == []


def test_chart_title_metrics_are_in_the_glossary(client: TestClient) -> None:
    """Finding 8: AP (PR title) and AUC (ROC title) were missing from the glossary."""
    standard(client, "D07", n_model_features=2)
    data = build_report_data(
        request_for(client),
        ReportOptions(sections_off=frozenset({"screening", "models"})),
        lambda: CLOCK,
    )
    html = render_html(data)
    assert ": AP " in html and ": AUC " in html
    assert 'data-glossary="average_precision"' in html
    assert 'data-glossary="auc"' in html


def test_report_file_route_checks_the_token(client: TestClient) -> None:
    """Finding 17: the traversal check never reached the route; these do."""
    standard(client, "D07", n_model_features=2, evaluate=False)
    # these reach the route and fail its token check
    for name in ("session.json", "..%5csession.json", "x" * 32 + ".pdf", "0" * 32 + ".pdf"):
        r = client.get(f"/api/report/file/{name}")
        assert r.status_code == 404, name
        assert r.json()["error"]["code"] == "unknown_report", name
    # an encoded "../" is resolved before routing and matches no route at all
    assert client.get("/api/report/file/%2e%2e%2fsession.json").status_code == 404


def test_unknown_note_section_has_its_own_message(client: TestClient) -> None:
    """Finding 18: an unknown note key was answered with 'section_required'."""
    standard(client, "D07", n_model_features=2, evaluate=False)
    r = client.post(
        "/api/report", json={"format": "html", "sections": SECTIONS, "notes": {"nope": "x"}}
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "unknown_section"
    assert "nope" in r.json()["error"]["message"]


def test_exported_html_carries_a_strict_csp(client: TestClient) -> None:
    """Finding 11: the exported file blocks every load, even in an unguarded browser."""
    standard(client, "D07", n_model_features=2, evaluate=False)
    html = render_html(_data(client))
    csp = (
        "default-src 'none'; img-src data:; font-src data:; style-src 'unsafe-inline'; "
        "script-src 'unsafe-inline'; connect-src 'none'; form-action 'none'; base-uri 'none'"
    )
    assert f'<meta http-equiv="Content-Security-Policy" content="{csp}">' in html
