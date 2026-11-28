"""M10-T09: report endpoint (REQ-3-13 /report, REQ-10.2-07)."""

from __future__ import annotations

import io
import json
import time
from typing import Any

from fastapi.testclient import TestClient
from pypdf import PdfReader

from tests.report.scenarios import standard

SECTIONS = ["summary", "data", "split", "screening", "operating_point", "models", "errors",
            "test_log", "glossary", "reproducibility"]  # fmt: skip


def _task(client: TestClient, tid: str, timeout: float = 240.0) -> dict[str, Any]:
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        s: dict[str, Any] = client.get(f"/api/tasks/{tid}").json()
        if s["status"] in ("done", "failed", "cancelled"):
            return s
        time.sleep(0.2)
    raise AssertionError("task did not finish")


def test_html_report(client: TestClient) -> None:
    standard(client, "D07", n_model_features=2)
    r = client.post(
        "/api/report",
        json={"format": "html", "sections": SECTIONS, "notes": {"split": "ok"}, "author": "A"},
    )
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/html")
    assert "attachment" in r.headers["content-disposition"]
    assert r.headers["content-disposition"].endswith('.html"')
    assert 'data-section="summary"' in r.text and "Author note" in r.text


def test_json_report(client: TestClient) -> None:
    standard(client, "D07", n_model_features=2)
    r = client.post("/api/report", json={"format": "json", "sections": SECTIONS})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/json")
    doc = json.loads(r.text)
    assert doc["classifier"]["kind"] == "linear" and doc["numbers"]


def test_pdf_report_is_a_task_with_progress(client: TestClient) -> None:
    standard(client, "D07", n_model_features=2)
    r = client.post("/api/report", json={"format": "pdf", "sections": SECTIONS})
    assert r.status_code == 202, r.text
    s = _task(client, r.json()["task_id"])
    assert s["status"] == "done", s
    assert s["progress"] == 1.0
    f = client.get(f"/api/report/file/{s['result']['file']}")
    assert f.status_code == 200 and f.headers["content-type"] == "application/pdf"
    assert len(PdfReader(io.BytesIO(f.content)).pages) == s["result"]["pages"]
    assert client.get("/api/report/file/../session.json").status_code in (404, 422)


def test_preview_images(client: TestClient) -> None:
    standard(client, "D07", n_model_features=2)
    r = client.post("/api/report", json={"format": "preview", "sections": SECTIONS})
    assert r.status_code == 202, r.text
    s = _task(client, r.json()["task_id"])
    assert s["status"] == "done", s
    images = s["result"]["images"]
    assert images and all(i.startswith("data:image/png;base64,") for i in images)


def test_no_operating_point_is_409(client: TestClient) -> None:
    client.post("/api/dataset/synthetic", json={"id": "D07"})
    r = client.post("/api/report", json={"format": "html", "sections": SECTIONS})
    assert r.status_code == 409
    assert r.json()["error"]["action"] == "Set an operating point first"


def test_sections_rules(client: TestClient) -> None:
    standard(client, "D07", n_model_features=2)
    optional_off = [s for s in SECTIONS if s not in ("screening", "glossary")]
    r = client.post("/api/report", json={"format": "html", "sections": optional_off})
    assert r.status_code == 200 and 'data-section="screening"' not in r.text
    missing_fixed = [s for s in SECTIONS if s != "split"]
    r = client.post("/api/report", json={"format": "html", "sections": missing_fixed})
    assert r.status_code == 422 and "always included" in r.json()["error"]["message"]
    r = client.post("/api/report", json={"format": "html", "sections": SECTIONS, "caveats": []})
    assert r.status_code == 422  # no field can remove a caveat
