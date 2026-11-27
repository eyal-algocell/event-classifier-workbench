"""M10-T11 (perf): report latency for the D17 analysis with cached results (REQ-15-06)."""

from __future__ import annotations

import datetime as dt
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ecw.report.data import ReportOptions, build_report_data
from ecw.report.html import render_html
from ecw.report.pdf import render_report_pdf
from tests.report.scenarios import request_for, standard

HTML_BUDGET_S = 5.0
PDF_BUDGET_S = 20.0


def _best(fn: object, n: int = 3) -> float:
    times = []
    for _ in range(n):
        t0 = time.perf_counter()
        fn()  # type: ignore[operator]
        times.append(time.perf_counter() - t0)
    return min(times)


@pytest.mark.perf
def test_report_budgets(client: TestClient, tmp_path: Path) -> None:
    standard(client, "D17")
    request = request_for(client)

    def data() -> object:
        return build_report_data(request, ReportOptions(), lambda: dt.datetime.now(dt.UTC))

    render_html(data())  # fills every cache the report reads (B = 2,000 included)
    html_s = _best(lambda: render_html(data()))
    pdf_s = _best(lambda: render_report_pdf(data(), workdir=tmp_path))
    print(f"report D17: HTML {html_s:.2f} s, PDF {pdf_s:.2f} s (best of 3)")
    assert html_s <= HTML_BUDGET_S, html_s
    assert pdf_s <= PDF_BUDGET_S, pdf_s
