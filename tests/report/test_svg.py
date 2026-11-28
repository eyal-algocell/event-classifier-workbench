"""M10-T05: report SVG charts (REQ-11.3-03, REQ-10.3-01, REQ-10.3-02)."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

import pytest

from ecw.report import svg

NS = "{http://www.w3.org/2000/svg}"
TOKENS = (Path(svg.__file__).parent / "templates" / "tokens.css").read_text(encoding="utf-8")


def _token(name: str) -> str:
    light = TOKENS.split(':root[data-theme="dark"]')[0]
    m = re.search(rf"--{name}:\s*(#[0-9a-fA-F]{{6}})", light)
    assert m
    return m.group(1)


ROC = ([0.0, 0.05, 0.2, 0.5, 1.0], [0.0, 0.6, 0.85, 0.95, 1.0])
CHARTS: dict[str, Callable[[], str]] = {
    "histogram": lambda: svg.histogram(
        edges=[0, 1, 2, 3, 4],
        pos=[1, 5, 20, 9],
        neg=[12, 30, 6, 2],
        threshold=2.5,
        feature="ttc_s",
        title="Feature ttc_s separates the classes",
        part="Train",
    ),
    "roc_single": lambda: svg.roc(
        [("ttc_s", *ROC)],
        point=(0.05, 0.6),
        title="91% of true events are caught at 1% false alarms",
        part="Train",
    ),
    "roc_overlay": lambda: svg.roc(
        [("a", *ROC), ("b", [0, 0.5, 1], [0, 0.7, 1]), ("c", [0, 1], [0, 1])],
        title="Three features compared",
        part="Validation",
    ),
    "roc_band": lambda: svg.roc(
        [("ttc_s", *ROC)],
        band=([0.0, 0.5, 1.0], [0.0, 0.85, 1.0], [0.1, 0.98, 1.0]),
        title="With its 95% band",
        part="Train",
    ),
    "pr": lambda: svg.pr(
        [0.0, 0.5, 0.9, 1.0],
        [1.0, 0.9, 0.7, 0.5],
        point=(0.9, 0.7),
        chance=0.5,
        title="Precision stays high",
        part="Train",
    ),
    "stability": lambda: svg.stability(
        edges=[1.0, 1.1, 1.2, 1.3], counts=[40, 120, 40], title="Stable threshold", part="Train"
    ),
    "coefficients": lambda: svg.coefficients(
        [("f1", 2.6), ("f2", -2.0), ("intercept", -1.3)], title="f1 raises the score", part="Train"
    ),
}
SERIES = {
    "histogram": 2,
    "roc_single": 1,
    "roc_overlay": 3,
    "roc_band": 1,
    "pr": 1,
    "stability": 1,
    "coefficients": 1,
}


def _parse(text: str) -> ET.Element:
    return ET.fromstring(text)  # noqa: S314 - parses our own generated SVG, not input


def _texts(root: ET.Element) -> list[str]:
    return ["".join(t.itertext()) for t in root.iter(f"{NS}text")]


@pytest.mark.parametrize("name", sorted(CHARTS))
def test_figure_rules(name: str) -> None:
    text = CHARTS[name]()
    root = _parse(text)
    assert root.tag == f"{NS}svg"
    title = root.find(f"{NS}title")
    assert title is not None and title.text
    visible = next(t for t in root.iter(f"{NS}text") if t.get("class") == "chart-title")
    assert " ".join(visible.itertext()) == title.text  # the finding is the visible title too
    axes = [t for t in root.iter(f"{NS}text") if "axis-label" in (t.get("class") or "")]
    assert len(axes) == 2
    assert all(re.search(r"\(.+\)", "".join(a.itertext())) for a in axes)  # units in brackets
    legend = [g for g in root.iter(f"{NS}g") if g.get("class") == "legend"]
    assert (len(legend) == 1) == (SERIES[name] > 1)
    caption = [t for t in root.iter(f"{NS}text") if t.get("class") == "caption"]
    assert len(caption) == 1 and re.fullmatch(
        r"Data: (Train|Validation|Test|all data)\.", caption[0].text or ""
    )
    assert root.find(f".//{NS}image") is None
    assert "href" not in text
    assert text == CHARTS[name]()  # byte-identical across runs


@pytest.mark.parametrize("name", ["roc_single", "roc_overlay", "roc_band", "pr"])
def test_roc_pr_square_with_dashed_chance_line(name: str) -> None:
    root = _parse(CHARTS[name]())
    plot = next(r for r in root.iter(f"{NS}rect") if r.get("class") == "plot-area")
    assert plot.get("width") == plot.get("height")
    ticks = [t for t in _texts(root)]
    assert "0.0" in ticks and "1.0" in ticks
    chance = [e for e in root.iter() if (e.get("class") or "") == "chance"]
    assert chance and all(c.get("stroke-dasharray") for c in chance)


def test_class_colors_come_from_tokens() -> None:
    root = _parse(CHARTS["histogram"]())
    fills = {
        r.get("fill") for r in root.iter(f"{NS}rect") if (r.get("class") or "").startswith("bar")
    }
    assert {_token("class-true"), _token("class-false")} <= fills


def test_points_carry_tooltips() -> None:
    root = _parse(CHARTS["roc_single"]())
    tips = [e.get("data-tip") for e in root.iter() if e.get("data-tip")]
    assert tips and any("FPR" in t and "TPR" in t for t in tips if t)
    bars = _parse(CHARTS["histogram"]())
    assert any(e.get("data-tip") for e in bars.iter(f"{NS}rect"))


def test_operating_point_has_crosshair() -> None:
    root = _parse(CHARTS["roc_single"]())
    point = [e for e in root.iter(f"{NS}circle") if e.get("class") == "op-point"]
    assert len(point) == 1
    assert [e for e in root.iter(f"{NS}line") if e.get("class") == "crosshair"]


def test_histogram_draws_both_band_edges() -> None:
    """A band operating point shows its two edges; an edge outside the bins is not drawn."""
    root = _parse(
        svg.histogram(
            edges=[0, 1, 2, 3, 4],
            pos=[1, 5, 20, 9],
            neg=[12, 30, 6, 2],
            band=(1.25, 2.75),
            feature="ttc_s",
            title="t",
            part="Train",
        )
    )
    lines = [e for e in root.iter(f"{NS}line") if e.get("class") == "band-edge"]
    assert sorted(e.get("data-tip") or "" for e in lines) == ["band edge 1.25", "band edge 2.75"]
    assert not [e for e in root.iter(f"{NS}line") if e.get("class") == "threshold"]
    root = _parse(
        svg.histogram(
            edges=[0, 1, 2, 3, 4],
            pos=[1, 5, 20, 9],
            neg=[12, 30, 6, 2],
            band=(-5.0, 2.0),
            feature="ttc_s",
            title="t",
            part="Train",
        )
    )
    assert len([e for e in root.iter(f"{NS}line") if e.get("class") == "band-edge"]) == 1
