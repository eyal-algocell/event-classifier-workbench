"""M10-T10: report layout snapshot (REQ-14.1-07).

The HTML report's structure (tags, classes, sections, with all text and numbers masked)
must equal the stored snapshot. It changes only through an explicit
``pytest tests/report/test_snapshot.py --snapshot-update`` run, noted in PROGRESS.
"""

from __future__ import annotations

import datetime as dt
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ecw.report.data import ReportOptions, build_report_data
from ecw.report.html import render_html
from tests.report.scenarios import request_for, standard

SNAPSHOT = Path(__file__).parent / "snapshots" / "d07_standard.skeleton.txt"
CLOCK = dt.datetime(2026, 11, 27, 9, 30, tzinfo=dt.UTC)
KEEP = ("class", "data-section", "data-num-format", "data-metric", "data-recommended")


class _Skeleton(HTMLParser):
    VOID = {"meta", "link", "br", "img", "input"}

    def __init__(self) -> None:
        super().__init__()
        self.lines: list[str] = []
        self.depth = 0
        self.in_svg = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.in_svg:  # charts are checked by test_svg; their geometry follows the data
            if tag == "svg":
                self.in_svg += 1
            return
        a = dict(attrs)
        kept = " ".join(f'{k}="{a[k]}"' for k in KEEP if a.get(k))
        self.lines.append("  " * self.depth + f"<{tag}{' ' + kept if kept else ''}>")
        if tag == "svg":
            self.in_svg = 1
            return
        if tag not in self.VOID:
            self.depth += 1

    def handle_endtag(self, tag: str) -> None:
        if self.in_svg:
            if tag == "svg":
                self.in_svg -= 1
            return
        if tag not in self.VOID:
            self.depth = max(0, self.depth - 1)


def skeleton(html: str) -> str:
    p = _Skeleton()
    p.feed(html)
    return "\n".join(p.lines) + "\n"


def test_layout_snapshot(client: TestClient, request: pytest.FixtureRequest) -> None:
    standard(client, "D07", n_model_features=2)
    data = build_report_data(request_for(client), ReportOptions(author="A"), lambda: CLOCK)
    got = skeleton(render_html(data))
    if request.config.getoption("--snapshot-update"):
        SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
        SNAPSHOT.write_text(got, encoding="utf-8", newline="\n")
        pytest.skip("snapshot rewritten; note this run in docs/PROGRESS.md")
    assert SNAPSHOT.is_file(), "no snapshot yet: run with --snapshot-update once"
    want = SNAPSHOT.read_text(encoding="utf-8")
    assert got == want, "report layout changed: review, then rerun with --snapshot-update"
