"""M9-T04: chart tools (REQ-10.4-03, REQ-10.3-02 frame, REQ-10.3-01 markers)."""

from __future__ import annotations

import re
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

from playwright.sync_api import Page, expect

from tests.e2e.conftest import Server, open_single


def test_tooltip_export_copy(app: Page, server: Server) -> None:
    f = open_single(app, server)
    roc_panel = app.get_by_test_id("roc-panel")
    hover = roc_panel.get_by_test_id("roc-hover")
    box = hover.bounding_box()
    assert box
    app.mouse.move(box["x"] + box["width"] * 0.1, box["y"] + box["height"] * 0.15)
    tip = app.get_by_test_id("tooltip-values")
    expect(tip).to_be_visible()
    assert re.search(r"FPR [\d.]+ · TPR [\d.]+ · threshold", tip.inner_text())

    roc_panel.get_by_test_id("chart-export").click()
    with app.expect_download() as dl:
        roc_panel.get_by_test_id("export-svg").click()
    svg_text = Path(dl.value.path()).read_text(encoding="utf-8")
    root = ET.fromstring(svg_text)  # noqa: S314 - our own export, generated in this test
    assert root.tag.endswith("svg")
    assert "http" not in svg_text.replace("http://www.w3.org/2000/svg", "")
    assert "url(" not in svg_text and "var(--" not in svg_text
    width, height = int(float(root.get("width", "0"))), int(float(root.get("height", "0")))

    with app.expect_download() as dl2:
        roc_panel.get_by_test_id("export-png").click()
    png = Path(dl2.value.path()).read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack(">II", png[16:24])
    assert (w, h) == (width, height)

    app.context.grant_permissions(["clipboard-read", "clipboard-write"])
    roc_panel.get_by_test_id("export-csv").click()
    csv_text = app.evaluate("navigator.clipboard.readText()")
    lines = csv_text.strip().splitlines()
    assert lines[0] == "FPR,TPR,threshold"
    roc = server.api.post("/api/roc", json={"feature": f}).json()
    fpr = roc["roc"]["fpr"]
    if isinstance(fpr, list):
        assert len(lines) - 1 == len(fpr)
        assert float(lines[1].split(",")[0]) == fpr[0]
