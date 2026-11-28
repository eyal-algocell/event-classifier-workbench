"""M10-T06: HTML report (REQ-11.1-01, REQ-11.2-01..10 layout, REQ-11.3-04, -06, -07,
REQ-4-17, REQ-7.4-03, REQ-14.7-04)."""

from __future__ import annotations

import datetime as dt
import re
from html import escape as html_escape
from html.parser import HTMLParser
from typing import Any

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

from ecw.report.data import SECTION_TITLES, ReportOptionError, ReportOptions, build_report_data
from ecw.report.html import render_html
from tests.report.scenarios import ok, request_for, rev, standard

CLOCK = dt.datetime(2026, 11, 27, 9, 30, tzinfo=dt.UTC)


def _html(client: TestClient, **opts: Any) -> str:
    data = build_report_data(request_for(client), ReportOptions(**opts), lambda: CLOCK)
    return render_html(data)


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.refs: list[str] = []
        self.sections: list[str] = []
        self.metrics: set[str] = set()
        self.glossary: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        for k in ("src", "href", "xlink:href", "action"):
            if a.get(k):
                self.refs.append(str(a[k]))
        if tag == "section" and a.get("data-section"):
            self.sections.append(str(a["data-section"]))
        if a.get("data-metric"):
            self.metrics.add(str(a["data-metric"]))
        if a.get("data-glossary"):
            self.glossary.append(str(a["data-glossary"]))


def _parse(text: str) -> _Links:
    p = _Links()
    p.feed(text)
    return p


def test_self_contained_and_offline(client: TestClient) -> None:
    standard(client, "D07", n_model_features=2)
    html = _html(client)
    p = _parse(html)
    assert all(r.startswith(("data:", "#")) for r in p.refs), [
        r for r in p.refs if not r.startswith(("data:", "#"))
    ]
    assert "<style>" in html and "@font-face" in html and "<script>" in html
    assert not re.search(r"url\((?!data:|#)", html)
    # opened with every network request blocked, every chart shows and tooltips work
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        requests: list[str] = []

        def block(route: Any) -> None:
            requests.append(route.request.url)
            route.abort()

        page.route("**/*", block)
        page.set_content(html, wait_until="load")
        charts = page.locator("svg[role=img]")
        assert charts.count() >= 5
        for i in range(charts.count()):
            box = charts.nth(i).bounding_box()
            assert box and box["width"] > 100 and box["height"] > 100
        point = page.locator("[data-section=operating_point] circle.op-point").first
        point.hover()
        tip = page.locator("#tooltip")
        tip.wait_for(state="visible")
        assert "FPR" in tip.inner_text() and "TPR" in tip.inner_text()
        browser.close()
    assert requests == []


def test_sections_in_spec_order(client: TestClient) -> None:
    standard(client, "D07", n_model_features=2)
    p = _parse(_html(client))
    assert p.sections == list(SECTION_TITLES)


def test_page1_block(client: TestClient) -> None:
    a = standard(client, "D07", n_model_features=2)
    html = _html(client, author="A. Engineer")
    page1 = html.split('data-section="data"')[0]
    entry = client.get("/api/test-log").json()["entries"][-1]
    assert 'class="finding"' in page1 and "Recommended:" in page1
    assert 'class="rule-box"' in page1
    m = next(m for m in client.get("/api/models").json()["models"] if m["id"] == a.model)
    assert m["formula"] in page1
    tpr = next(c for c in entry["results"]["metrics"] if c["key"] == "tpr")
    assert tpr["ci"] is not None
    assert 'data-num-key="summary.headline.metrics.0.value"' in page1  # headline metrics
    assert "data-num-ci" in page1  # with their CIs
    assert 'class="caveats"' in page1
    assert "D07" in page1 and "2026-11-27" in page1 and "A. Engineer" in page1


def test_section_toggles(client: TestClient) -> None:
    standard(client, "D07", n_model_features=2)
    p = _parse(_html(client, sections_off=frozenset({"screening", "models", "errors", "glossary"})))
    assert p.sections == [
        "summary",
        "data",
        "split",
        "operating_point",
        "test_log",
        "reproducibility",
    ]
    for fixed in ("summary", "data", "split", "operating_point", "test_log", "reproducibility"):
        with pytest.raises(ReportOptionError):
            ReportOptions(sections_off=frozenset({fixed}))


def test_section6_only_if_fitted(client: TestClient) -> None:
    standard(client, "D07", model=False)
    assert "models" not in _parse(_html(client)).sections


def test_author_notes_marked_and_escaped(client: TestClient) -> None:
    standard(client, "D07", n_model_features=2)
    html = _html(client, notes={"split": "Checked by <b>me</b> & a colleague"})
    split = html.split('data-section="split"')[1].split("</section>")[0]
    assert 'class="author-note"' in split and "Author note" in split
    assert "Checked by &lt;b&gt;me&lt;/b&gt; &amp; a colleague" in split


def test_glossary_only_used_metrics(client: TestClient) -> None:
    standard(client, "D07", n_model_features=2)
    html = _html(client)
    body, glossary = html.split('data-section="glossary"')
    p_body, p_gloss = _parse(body), _parse(glossary)
    assert p_body.metrics and set(p_gloss.glossary) == p_body.metrics
    catalog = client.get("/api/catalog").json()
    for key in p_gloss.glossary:
        assert html_escape(catalog[key]["meaning"], quote=False) in glossary


def test_test_log_lists_every_evaluation(client: TestClient) -> None:
    a = standard(client, "D07", n_model_features=2)
    ok(
        client.post(
            "/api/model/evaluate",
            json={
                "config_name": "second look",
                "target": {"model": a.model},
                "revision": rev(client),
            },
        )
    )
    log = _html(client).split('data-section="test_log"')[1].split("</section>")[0]
    for e in client.get("/api/test-log").json()["entries"]:
        assert f'data-test-entry="{e["n"]}"' in log and e["config_name"] in log


def test_numbers_use_the_session_mode(client: TestClient) -> None:
    a = standard(client, "D07", n_model_features=2)
    t = client.get("/api/threshold", params={"feature": a.feature}).json()
    tpr = next(m for m in t["metrics"] if m["key"] == "tpr")["value"]
    from ecw.core.format import format_rate

    assert format_rate(tpr, "guided") in _html(client)
    client.put("/api/session/mode", json={"mode": "expert"})
    assert format_rate(tpr, "expert") in _html(client)


def test_autoescape_feature_names(client: TestClient) -> None:
    rows = ["label,<script>alert(1)</script>,f2"]
    import random

    rng = random.Random(7)
    for _ in range(400):
        y = rng.random() < 0.5
        rows.append(f"{int(y)},{rng.gauss(1.0 if y else 0.0, 1):.4f},{rng.gauss(0, 1):.4f}")
    r = client.post(
        "/api/dataset",
        params={"name": "x.csv"},
        content=("\n".join(rows) + "\n").encode(),
        headers={"content-type": "application/octet-stream"},
    )
    assert r.status_code == 200, r.text
    # the report needs a committed operating point (spec §11; the route answers 409)
    commit = client.post(
        "/api/threshold",
        json={"feature": "<script>alert(1)</script>", "commit": True, "revision": rev(client)},
    )
    assert commit.status_code == 200, commit.text
    html = _html(client)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
