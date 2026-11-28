"""M10-T07: PDF report (REQ-11.1-02, REQ-11.3-08, REQ-14.7-03)."""

from __future__ import annotations

import datetime as dt
import io
import re
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from ecw.core.format import format_rate
from ecw.report.data import SECTION_TITLES, ReportOptions, build_report_data
from ecw.report.pdf import render_report_pdf
from tests.report.scenarios import ok, request_for, rev, standard

CLOCK = dt.datetime(2026, 11, 27, 9, 30, tzinfo=dt.UTC)
STAMP = re.compile(r"Page (\d+) of (\d+)")
# the bottom of a chart: if one of these opens a page, a figure was split
CHART_TAIL = (
    "Data: ",
    "False positive rate (FPR",
    "Recall (TPR",
    "Events (count)",
    "Resamples (count)",
    "Coefficient (score",
)


def _pdf(client: TestClient, tmp_path: Path, **opts: Any) -> tuple[PdfReader, Any]:
    data = build_report_data(request_for(client), ReportOptions(**opts), lambda: CLOCK)
    pdf = render_report_pdf(data, workdir=tmp_path)
    return PdfReader(io.BytesIO(pdf)), data


def _body_lines(page: Any) -> list[str]:
    """The page's text without the stamped header and footer (they come last)."""
    lines = [ln.strip() for ln in page.extract_text().split("\n") if ln.strip()]
    titles = set(SECTION_TITLES.values())
    while lines and (STAMP.fullmatch(lines[-1]) or lines[-1] in titles):
        lines.pop()
    return lines


@pytest.mark.parametrize("dataset", ["D01", "D05", "D17"])
def test_renders_for_scripted_analyses(client: TestClient, tmp_path: Path, dataset: str) -> None:
    standard(client, dataset)
    reader, _ = _pdf(client, tmp_path)
    assert 1 <= len(reader.pages)
    for page in reader.pages:
        assert abs(float(page.mediabox.width) - 595.28) <= 1
        assert abs(float(page.mediabox.height) - 841.89) <= 1


def test_d17_page_count(client: TestClient, tmp_path: Path) -> None:
    standard(client, "D17")  # target FPR 1%, 60/20/20, LR on the top 5, one Test evaluation
    reader, _ = _pdf(client, tmp_path)
    assert 6 <= len(reader.pages) <= 10, len(reader.pages)


def test_page_numbers_and_headers(client: TestClient, tmp_path: Path) -> None:
    standard(client, "D17")
    reader, data = _pdf(client, tmp_path)
    n = len(reader.pages)
    included = [SECTION_TITLES[k] for k in data.included()]
    seen = []
    for k, page in enumerate(reader.pages, start=1):
        lines = [ln.strip() for ln in page.extract_text().split("\n") if ln.strip()]
        assert lines[-1] == f"Page {k} of {n}", lines[-3:]
        assert lines[-2] in included, lines[-3:]
        seen.append(included.index(lines[-2]))
    assert seen == sorted(seen) and seen[0] == 0


def test_no_figure_is_split(client: TestClient, tmp_path: Path) -> None:
    standard(client, "D17")
    reader, _ = _pdf(client, tmp_path)
    for k, page in enumerate(reader.pages, start=1):
        lines = _body_lines(page)
        assert lines, k
        assert not lines[0].startswith(CHART_TAIL), (k, lines[:3])


def test_fonts_are_embedded(client: TestClient, tmp_path: Path) -> None:
    standard(client, "D07", n_model_features=2)
    reader, _ = _pdf(client, tmp_path)
    for page in reader.pages:
        fonts = (page.get("/Resources") or {}).get("/Font") or {}
        for name in fonts:
            font = fonts[name].get_object()
            if font.get("/Subtype") == "/Type3":  # glyphs drawn by procedures in the PDF
                assert font.get("/CharProcs"), name
                continue
            if font.get("/Subtype") == "/Type0":
                font = font["/DescendantFonts"][0].get_object()
            desc = font["/FontDescriptor"].get_object()
            assert any(k in desc for k in ("/FontFile", "/FontFile2", "/FontFile3")), name


def test_page1_has_rule_test_metrics_and_caveats(client: TestClient, tmp_path: Path) -> None:
    a = standard(client, "D07", n_model_features=2)
    reader, data = _pdf(client, tmp_path)
    page1 = " ".join(reader.pages[0].extract_text().split())
    model = next(m for m in client.get("/api/models").json()["models"] if m["id"] == a.model)
    assert model["formula"].split(" + ")[0] in page1  # the rule (it wraps; its start)
    entry = client.get("/api/test-log").json()["entries"][-1]
    for card in entry["results"]["metrics"]:
        if card["key"] in ("tpr", "fpr", "precision"):
            assert format_rate(card["value"], "guided") in page1
    for c in data.sections["summary"]["caveats"][:3]:
        assert " ".join(c["text"].split())[:40] in page1


def test_continued_tables_repeat_their_header(client: TestClient, tmp_path: Path) -> None:
    a = standard(client, "D07", n_model_features=2)
    for i in range(70):  # a test log long enough to run onto a second page
        ok(
            client.post(
                "/api/model/evaluate",
                json={
                    "config_name": f"look {i}",
                    "target": {"model": a.model},
                    "revision": rev(client),
                },
            )
        )
    reader, _ = _pdf(client, tmp_path)
    pages = [
        _body_lines(p)
        for p in reader.pages
        if any(re.match(r"\d+ \S+ look \d+", ln) for ln in _body_lines(p))
    ]
    assert len(pages) >= 2, "the test log should span pages for this check"
    for lines in pages[1:]:
        first_row = next(i for i, ln in enumerate(lines) if re.match(r"\d+ \S+ look \d+", ln))
        header = " ".join(lines[:first_row])
        assert "When" in header and "Configuration" in header, lines[: first_row + 1]
