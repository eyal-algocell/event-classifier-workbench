"""The HTML report (spec §11.1-§11.3): one self-contained file.

Fonts, styles, the tooltip script and every chart are inlined; nothing refers to
anything outside the file. Jinja2 autoescapes all text. Numbers are printed only through
`num`/`ci`, which format them with ``ecw.core.format`` in the session's mode and tag
them with their path in the report data (``data-num-key``), so tests can check each
against the API. Metric names go through `metric`, and the glossary lists exactly the
metrics the body used.
"""

from __future__ import annotations

import base64
import json
import math
from functools import cache
from pathlib import Path
from typing import Any

import jinja2
from markupsafe import Markup, escape

from ecw import __version__
from ecw.core.format import format_ci, format_count, format_rate, format_sig3, format_threshold
from ecw.report import svg
from ecw.report.caveats import Caveat, build_caveats, page1
from ecw.report.data import SECTION_TITLES, ReportData
from ecw.report.sentences import section_sentence

TEMPLATES = Path(__file__).parent / "templates"


def _trusted(html: str) -> Markup:
    """Mark as safe HTML that this module built: escaped values inside fixed tags, our
    own SVG (whose text svg.py escapes) and our own asset files. Never user input."""
    return Markup(html)  # noqa: S704 - see docstring


@cache
def _env() -> jinja2.Environment:
    return jinja2.Environment(
        loader=jinja2.FileSystemLoader(TEMPLATES),
        autoescape=True,
        undefined=jinja2.StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )


@cache
def _asset(name: str) -> str:
    return (TEMPLATES / name).read_text(encoding="utf-8")


@cache
def font_uri() -> str:
    data = (TEMPLATES / "fonts" / "inter-latin-wght-normal.woff2").read_bytes()
    return "data:font/woff2;base64," + base64.b64encode(data).decode("ascii")


def resolve(sections: dict[str, Any], key: str) -> Any:
    """The value at a dotted path into the report data (list items by index)."""
    node: Any = sections
    for part in key.split("."):
        node = node[int(part)] if isinstance(node, list) else node[part]
    return node


def format_value(value: Any, kind: str, mode: str) -> str:
    """How the report prints a number of each kind (the screens' rules, spec §10.3)."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "—"
    if kind == "rate":
        return format_rate(float(value), mode)  # type: ignore[arg-type]
    if kind == "count":
        return format_count(value)
    if kind == "threshold":
        return format_threshold(float(value))
    if kind == "p":
        return "<0.001" if float(value) < 0.001 else f"{float(value):.3f}"
    return format_sig3(float(value))


def format_interval(value: Any, kind: str, mode: str) -> str:
    if value is None:  # no interval at all (undefined): one dash
        return "—"
    lo, hi = value
    nan = float("nan")
    lo = nan if lo is None else float(lo)
    hi = nan if hi is None else float(hi)
    return format_ci(lo, hi, mode if kind == "rate" else "expert")  # type: ignore[arg-type]


class _Helpers:
    """Functions the templates call; they record which metrics the body names."""

    def __init__(self, data: ReportData) -> None:
        self.data = data
        self.metrics: set[str] = set()
        self.printed: dict[str, str] = {}  # every number key the body prints, with its format
        self.catalog = _catalog()

    def num(self, key: str, kind: str = "rate") -> Markup:
        self.printed[key] = kind
        text = format_value(resolve(self.data.sections, key), kind, self.data.mode)
        return _trusted(
            f'<span class="num" data-num-key="{escape(key)}" data-num-format="{kind}">'
            f"{escape(text)}</span>"
        )

    def ci(self, key: str, kind: str = "rate") -> Markup:
        self.printed[key] = f"ci-{kind}"
        text = format_interval(resolve(self.data.sections, key), kind, self.data.mode)
        return _trusted(
            f'<span class="num ci" data-num-key="{escape(key)}" data-num-format="ci-{kind}" '
            f'data-num-ci="1">{escape(text)}</span>'
        )

    def metric(self, key: str, label: str | None = None) -> Markup:
        if key not in self.catalog:
            raise KeyError(f"metric {key!r} is not in the catalog")
        self.metrics.add(key)
        name = label or self.catalog[key]["name"]
        return _trusted(f'<span class="metric" data-metric="{escape(key)}">{escape(name)}</span>')


@cache
def _catalog() -> dict[str, Any]:
    from ecw.api.routes.catalog import catalog

    return catalog()


def _unpack(v: Any) -> list[float]:
    if isinstance(v, dict) and "b64" in v:
        import numpy as np

        dtype = "<i8" if v["dtype"] == "int64" else "<f8"
        return [float(x) for x in np.frombuffer(base64.b64decode(v["b64"]), dtype=dtype)]
    return [float("nan") if x is None else float(x) for x in v]


def _metric(cards: list[dict[str, Any]], key: str) -> float:
    for c in cards:
        if c["key"] == key and c["value"] is not None:
            return float(c["value"])
    return float("nan")


def _float(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _charts(data: ReportData, sentences: dict[str, str], used: set[str]) -> dict[str, Any]:
    """The report's figures. Metrics named in a chart title are added to ``used``, so
    the glossary defines them too."""
    s = data.sections
    out: dict[str, Any] = {"coefficients": {}}
    sc = s["screening"]
    if sc:
        curves = [
            (f, _unpack(r["roc"]["fpr"]), _unpack(r["roc"]["tpr"])) for f, r in sc["roc"].items()
        ]
        out["screening_roc"] = _trusted(
            svg.roc(curves, title=sentences.get("screening", ""), part=sc["part"])
        )
    op = s["operating_point"]
    if op:
        t, roc, u = op["threshold"], op["roc"], op["uncertainty"]
        d = op["distribution"]
        out["histogram"] = _trusted(
            svg.histogram(
                edges=d["edges"],
                pos=d["pos_counts"],
                neg=d["neg_counts"],
                feature=op["feature"],
                threshold=_float(t.get("threshold")) if t.get("form") != "band" else None,
                band=(_float(t["a"]), _float(t["b"])) if t.get("form") == "band" else None,
                title=sentences.get("operating_point", ""),
                part=d.get("part", t["part"]),
            )
        )
        tpr, fpr, precision = (_metric(t["metrics"], k) for k in ("tpr", "fpr", "precision"))
        used |= {"auc", "average_precision"}  # the ROC and PR titles below
        band = u["roc_band"]
        out["op_roc"] = _trusted(
            svg.roc(
                [(op["feature"], _unpack(roc["roc"]["fpr"]), _unpack(roc["roc"]["tpr"]))],
                point=(fpr, tpr),
                # the interval belongs to the threshold curve; a band's point is off it
                band=None
                if t.get("form") == "band"
                else (band["grid"], band["lower"], band["upper"]),
                title=f"ROC of {op['feature']}: AUC {format_sig3(roc['auc'])}",
                part=t["part"],
            )
        )
        c = t["confusion"]["counts"]
        prevalence = (c["tp"] + c["fn"]) / max(1, sum(c.values()))
        out["op_pr"] = _trusted(
            svg.pr(
                _unpack(roc["pr"]["recall"]),
                _unpack(roc["pr"]["precision"]),
                point=(tpr, precision),
                chance=prevalence,
                title=f"Precision–recall of {op['feature']}: AP {format_sig3(roc['ap'])}",
                part=t["part"],
            )
        )
        st = u["stability"]
        out["stability"] = _trusted(
            svg.stability(
                edges=st["histogram"]["edges"],
                counts=st["histogram"]["counts"],
                title=st["text"],
                part=t["part"],
            )
        )
    md = s["models"]
    if md and md["comparison"]:
        cmp = md["comparison"]
        curves = [(n, _unpack(r["fpr"]), _unpack(r["tpr"])) for n, r in cmp["roc"].items()]
        out["models_roc"] = _trusted(
            svg.roc(curves, title=sentences.get("models", ""), part=cmp["part"])
        )
    for m in (md or {}).get("models", []):
        if m.get("terms"):
            terms = [(t["label"], float(t["coef"])) for t in m["terms"]]
            out["coefficients"][m["id"]] = _trusted(
                svg.coefficients(
                    terms, title=f"Coefficients of {m['id']} ({m['family']})", part="Train"
                )
            )
    return out


def _roles(mapping: dict[str, Any]) -> list[tuple[str, list[str]]]:
    """Columns grouped by role (label first), so 40 features take one line, not 40."""
    groups: dict[str, list[str]] = {}
    for col, role in mapping["roles"].items():
        groups.setdefault(str(role), []).append(str(col))
    order = ["label", "feature", "group", "time", "id", "ignore"]
    return sorted(groups.items(), key=lambda kv: order.index(kv[0]) if kv[0] in order else 99)


_HANDLING_KINDS = {
    "missing": "Missing values",
    "infinite": "Infinite values",
    "sentinel": "Sentinel values",
    "non_numeric": "Non-numeric text",
}


def _handling_groups(handling: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Handling choices (V5–V8) grouped by kind of cell and policy, listing only the
    features with affected cells, so a 40-feature file takes a few rows."""
    groups: dict[tuple[str, str], list[tuple[int, str]]] = {}
    for i, r in enumerate(handling):
        for key in _HANDLING_KINDS:
            choice = r.get(key)
            if choice and choice.get("cells"):
                groups.setdefault((key, str(choice["policy"])), []).append((i, str(r["feature"])))
    return [
        {"key": key, "kind": _HANDLING_KINDS[key], "policy": policy, "items": items}
        for (key, policy), items in groups.items()
    ]


def render_html(data: ReportData, extra_css: str = "") -> str:
    """The report as one HTML document. ``extra_css`` is added for printing (PDF)."""
    return _render(data, extra_css)[0]


def printed_numbers(data: ReportData) -> dict[str, str]:
    """Every number key the HTML report prints, with its format (``ci-`` for an interval);
    the JSON report lists the ones that are undefined. Renders the report (which also sets
    the glossary section to the metrics the body names)."""
    return _render(data)[1]


def _render(data: ReportData, extra_css: str = "") -> tuple[str, dict[str, str]]:
    caveats = build_caveats(data)
    data.sections["summary"]["caveats"] = [c.to_json() for c in caveats]  # type: ignore[index]
    shown, more = page1(caveats, data.options.sections_off)
    included = data.included()
    later: dict[str, list[Caveat]] = {}
    for c in caveats:
        if c not in shown:
            later.setdefault(c.section, []).append(c)
    helpers = _Helpers(data)
    macros = _env().get_template("sections.html.j2").module
    sentences: dict[str, str] = {}

    def render(key: str) -> str:
        sentences[key] = section_sentence(key, data.sections, data.mode)
        h = {
            "title": SECTION_TITLES[key],
            "sentence": sentences[key],
            "note": data.options.notes.get(key, ""),
            "caveats": later.get(key, []),
            "page1": shown,
            "more": more,
            "num": helpers.num,
            "ci": helpers.ci,
            "metric": helpers.metric,
            "charts": charts,
            "roles": _roles,
            "handling_groups": _handling_groups,
            "settings_json": json.dumps(
                data.sections["reproducibility"]["settings"],  # type: ignore[index]
                sort_keys=True,
                separators=(", ", ": "),  # complete but compact: wraps in a few lines
            ),
        }
        return str(getattr(macros, key)(data.sections[key], h))

    # sentences first: chart titles state each section's finding
    for key in included:
        if key != "glossary":
            sentences[key] = section_sentence(key, data.sections, data.mode)
    charts = _charts(data, sentences, helpers.metrics)
    parts = {key: render(key) for key in included if key != "glossary"}
    if "glossary" in included:
        # exactly the metrics the body named, in catalog order, with catalog texts
        cat = helpers.catalog
        data.sections["glossary"] = {
            "entries": [
                {"key": k, **{f: cat[k][f] for f in ("name", "aliases", "meaning", "formula")}}
                for k in cat
                if k in helpers.metrics
            ]
        }
        parts["glossary"] = render("glossary")
    body = "\n".join(parts[k] for k in included)
    summary = data.sections["summary"] or {}
    doc = (
        _env()
        .get_template("report.html.j2")
        .render(
            dataset=summary.get("dataset", ""),
            date=str(summary.get("date", ""))[:10],
            author=summary.get("author", ""),
            version=__version__,
            font_uri=_trusted(font_uri()),
            tokens_css=_trusted(_asset("tokens.css")),
            report_css=_trusted(_asset("report.css")),
            extra_css=_trusted(extra_css),
            tooltip_js=_trusted(_asset("tooltip.js")),
            body=_trusted(body),
        )
    )
    return doc, helpers.printed
