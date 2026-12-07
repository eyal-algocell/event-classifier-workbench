"""M10-T10: every report number equals the engine's output (REQ-14.7-01, REQ-11.3-04).

Expected values come from the public API for the same session: the test builds its own
mirror of the report data from API calls and formats each value with ecw.core.format,
then compares every number the HTML prints (each carries data-num-key), the raw values
in the JSON report, and the headline numbers in the PDF text.
"""

from __future__ import annotations

import datetime as dt
import html as htmlmod
import io
import json
import re
import time
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from ecw.core.format import format_ci, format_count, format_rate, format_sig3, format_threshold
from ecw.report.data import ReportOptions, build_report_data
from ecw.report.html import render_html
from ecw.report.json_report import render_json
from ecw.report.pdf import render_report_pdf
from tests.report.scenarios import request_for, standard

CLOCK = dt.datetime(2026, 11, 27, 9, 30, tzinfo=dt.UTC)


def _wait(client: TestClient, tid: str) -> dict[str, Any]:
    for _ in range(1200):
        t: dict[str, Any] = client.get(f"/api/tasks/{tid}").json()
        if t["status"] == "done":
            return t
        assert t["status"] in ("queued", "running"), t
        time.sleep(0.25)
    raise AssertionError("task did not finish")


def _mirror(client: TestClient, feature: str) -> dict[str, Any]:
    """The report's data, rebuilt from public API calls only."""
    session = client.get("/api/session").json()
    ds = client.get("/api/dataset").json()
    ranking = client.get("/api/ranking").json()
    usable = [r["feature"] for r in ranking["rows"] if not r.get("excluded")]
    log = client.get("/api/test-log").json()["entries"]
    models = client.get("/api/models").json()
    t = client.get("/api/threshold", params={"feature": feature}).json()
    refine = client.post("/api/uncertainty", json={"target": {"feature": feature}, "refine": True})
    unc = _wait(client, refine.json()["task_id"])["result"]
    cfg = session["config"]["split"]["config"]
    split: dict[str, Any] = {}
    if cfg:
        split = client.post(
            "/api/split",
            json={
                "mode": cfg["mode"],
                "proportions": [cfg["train"], cfg["validation"], cfg["test"]],
                "seed": cfg["seed"],
                "preview": True,
            },
        ).json()
    rec = log[-1]["results"]["target"] if log else None
    target = f"model:{rec['model']}" if rec and "model" in rec else f"feature:{feature}"
    part = "validation" if cfg else "all"
    fp = client.get(
        "/api/errors", params={"target": target, "part": part, "tab": "fp", "limit": 10}
    )
    fn = client.get(
        "/api/errors", params={"target": target, "part": part, "tab": "fn", "limit": 10}
    )
    rows = fp.json()["rows"] + fn.json()["rows"]
    rows.sort(
        key=lambda r: (r["margin"] is None, -abs(r["margin"]) if r["margin"] is not None else 0)
    )
    slices = client.get("/api/slices", params={"target": target, "feature": feature, "part": part})
    return {
        "summary": {"headline": {"metrics": log[-1]["results"]["metrics"] if log else []}},
        "data": {
            "rows": ds["dataset"]["rows"],
            "class_counts": [{"value": k, "count": v} for k, v in ds["label_counts"].items()],
            "handling": ds["handling_summary"],
        },
        "split": {"parts": split.get("parts")},
        "screening": {
            "rows": ranking["rows"][:10],
            "roc": {f: client.post("/api/roc", json={"feature": f}).json() for f in usable[:3]},
        },
        "operating_point": {"threshold": t, "uncertainty": unc},
        "models": {"models": models["models"], "comparison": models["comparison"]},
        "errors": {
            "counts": {"fp": fp.json()["counts"]["fp"], "fn": fp.json()["counts"]["fn"]},
            "most_confident": rows[:10],
            "slices": slices.json(),
        },
        "test_log": {"entries": log},
    }


def _at(tree: Any, key: str) -> Any:
    for part in key.split("."):
        tree = tree[int(part)] if isinstance(tree, list) else tree[part]
    return tree


def _format(value: Any, fmt: str, mode: str) -> str:
    """The screens' rules (§10.3), applied here independently of the report code."""
    if fmt.startswith("ci-"):
        if value is None:  # no interval at all: printed as one dash
            return "—"
        lo, hi = (float("nan") if v is None else float(v) for v in value)
        return format_ci(lo, hi, mode if fmt == "ci-rate" else "expert")  # type: ignore[arg-type]
    if value is None:
        return "—"
    return {
        "rate": lambda: format_rate(float(value), mode),  # type: ignore[arg-type]
        "count": lambda: format_count(value),
        "sig3": lambda: format_sig3(float(value)),
        "threshold": lambda: format_threshold(float(value)),
        "p": lambda: "<0.001" if float(value) < 0.001 else f"{float(value):.3f}",
    }[fmt]()


class _Nums(HTMLParser):
    """Collects tagged numbers, and text with digits outside tagged/whitelisted elements."""

    # elements whose digits are not statistics: headings, ids, codes, dates, versions,
    # settings, chart internals (checked by the chart tests), template sentences (T03)
    SKIP_TAGS = {"h1", "h2", "h3", "th", "code", "pre", "svg", "style", "script", "title", "dt"}
    SKIP_CLASSES = {
        "finding",
        "caveat",
        "caveats",
        "rule-box",
        "facts",
        "id",
        "label",
        "report-head",
        "glossary",
        "when",
        "author-note",
        "message",
        "metric",
        "na",  # a value that does not apply (e.g. the comparison's own baseline row), not a number
    }

    def __init__(self) -> None:
        super().__init__()
        self.stack: list[tuple[str, set[str], str | None, str | None]] = []
        self.tagged: list[tuple[str, str, str]] = []
        self.untagged: list[str] = []
        self._num: tuple[str, str] | None = None
        self._text = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if tag in ("meta", "link", "br", "img", "input"):
            return
        classes = set((a.get("class") or "").split())
        self.stack.append((tag, classes, a.get("data-num-key"), a.get("data-num-format")))
        if a.get("data-num-key"):
            self._num = (str(a["data-num-key"]), str(a["data-num-format"]))
            self._text = ""

    def handle_endtag(self, tag: str) -> None:
        if not self.stack:
            return
        t, _, key, fmt = self.stack.pop()
        if key and self._num:
            self.tagged.append((key, str(fmt), self._text))
            self._num = None

    def handle_data(self, data: str) -> None:
        if self._num is not None:
            self._text += data
            return
        # digits, or the dash the report prints for an undefined number: both must be tagged
        if not re.search(r"[\d—]", data):
            return
        for tag, classes, _, _ in self.stack:
            if tag in self.SKIP_TAGS or classes & self.SKIP_CLASSES:
                return
        self.untagged.append(data.strip())


SCENARIOS = {"D01": {}, "D05": {}, "D17": {}}


@pytest.mark.parametrize("dataset", sorted(SCENARIOS))
def test_html_numbers_equal_engine(client: TestClient, tmp_path: Path, dataset: str) -> None:
    a = standard(client, dataset)
    request = request_for(client)
    data = build_report_data(request, ReportOptions(), lambda: CLOCK)
    html = render_html(data)
    mirror = _mirror(client, a.feature)
    mode = client.get("/api/session").json()["mode"]
    p = _Nums()
    p.feed(html)
    assert len(p.tagged) > 50
    wrong = [
        (key, text, _format(_at(mirror, key), fmt, mode))
        for key, fmt, text in p.tagged
        if text != _format(_at(mirror, key), fmt, mode)
    ]
    assert not wrong, wrong[:10]
    assert not p.untagged, p.untagged[:20]  # every body number is tagged

    # the recommended rule on page 1 (exempt from the scan above) is the evaluated one
    box = re.search(r'<div class="rule-box"[^>]*>(.*?)</div>', html, re.DOTALL)
    assert box is not None
    log = mirror["test_log"]["entries"]
    target = log[-1]["results"]["target"] if log else {"feature": a.feature}
    if "model" in target:
        m = next(m for m in mirror["models"]["models"] if m["id"] == target["model"])
        want = f"{m['formula']}; true when score ≥ {format_threshold(float(m['threshold']))}"
    elif log:
        want = log[-1]["config"]["rule"]
    else:
        want = mirror["operating_point"]["threshold"]["rule"]
    assert htmlmod.unescape(box.group(1)) == want

    # the JSON report: the same keys carry the API's raw values exactly; every printed key is
    # there, an undefined one ("—", None in the API) as null
    doc = json.loads(render_json(data, request))
    numbers = {n["key"]: n["value"] for n in doc["numbers"]}
    for key, fmt, _ in p.tagged:
        value = _at(mirror, key)
        if fmt.startswith("ci-"):
            ends = [None, None] if value is None else list(value)  # no interval: both null
            assert [numbers[f"{key}.0"], numbers[f"{key}.1"]] == ends, key
        else:
            assert key in numbers and numbers[key] == value, key

    # the PDF: each formatted headline number is in its text
    pdf = PdfReader(io.BytesIO(render_report_pdf(data, workdir=tmp_path)))
    text = " ".join(" ".join(pg.extract_text() for pg in pdf.pages).split())
    for key, _fmt, shown in p.tagged:
        if key.startswith("summary.headline."):
            assert shown in text, (key, shown)
