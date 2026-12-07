"""The JSON report (spec §11.1): the deployable classifier definition (§8.5) plus every
number the report holds, for downstream tooling.

``classifier`` is exactly the export of the recommended configuration (the export route
for a model; ``export_definition`` of the current rule for a single feature). ``numbers``
lists every numeric leaf of the report data at full precision with its section and path;
values that are not finite are written as null with a reason, so the file never holds a
NaN or Infinity literal. A number the report prints as undefined ("—"; None in the report
data, e.g. a slice's TPR when it holds no true events) is written as null with the reason
"undefined"; for an interval, each undefined end is listed. A None the report does not print
as a number (an empty label, a missing badge) is not a number and is not listed.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from fastapi import Request

from ecw import __version__
from ecw.api.deps import workspace
from ecw.api.routes.models import export as export_route
from ecw.api.routes.models import feature_rule
from ecw.core.export import export_definition
from ecw.report.caveats import build_caveats
from ecw.report.data import ReportData
from ecw.report.html import printed_numbers
from ecw.report.sentences import section_sentence

SCHEMA = Path(__file__).parent / "report.schema.json"


def numeric_leaves(
    sections: dict[str, Any], keys: Iterable[str], printed: Mapping[str, str] | None = None
) -> list[dict[str, Any]]:
    """Every number in the given sections, in order. ``printed`` maps the keys the report
    prints as numbers to their format (``ci-...`` for an interval); those whose value is
    None are listed as undefined."""
    out: list[dict[str, Any]] = []
    printed = printed or {}
    intervals = {k for k, fmt in printed.items() if fmt.startswith("ci-")}
    undefined = set(printed) | {f"{k}.{i}" for k in intervals for i in (0, 1)}

    def walk(node: Any, path: str, section: str) -> None:
        if node is None and path in undefined:
            ends = [f"{path}.0", f"{path}.1"] if path in intervals else [path]
            for key in ends:
                out.append({"section": section, "key": key, "value": None, "reason": "undefined"})
        elif isinstance(node, dict):
            for k, v in node.items():
                walk(v, f"{path}.{k}", section)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}.{i}", section)
        elif isinstance(node, (int, float)) and not isinstance(node, bool):
            finite = not isinstance(node, float) or math.isfinite(node)
            reason = None
            if not finite:
                reason = "not a number" if math.isnan(node) else "infinite"
            out.append(
                {
                    "section": section,
                    "key": path,
                    "value": node if finite else None,
                    "reason": reason,
                }
            )

    for key in keys:
        if sections.get(key) is not None:
            walk(sections[key], key, key)
    return out


def classifier(request: Request, data: ReportData) -> dict[str, Any]:
    """The M6-T17 definition of the configuration page 1 recommends."""
    rec = data.sections["summary"]["recommended"]  # type: ignore[index]
    if rec["kind"] == "model":
        out: dict[str, Any] = export_route(str(rec["id"]), request)
        return out
    a = workspace(request).require()
    feature = str(rec["id"])
    rule, _ = feature_rule(a, feature)
    op = data.sections["operating_point"] or {}
    t = op["threshold"] if op.get("feature") == feature else None
    saved = a.state.config["features"].get(feature) or {}
    validation = None
    if t is not None and "Validation" in (t.get("parts") or {}):
        validation = {m["key"]: m["value"] for m in t["parts"]["Validation"]}
    return export_definition(
        rule,
        features=[feature],
        criterion=(
            {"name": "manual", "params": {}}  # a band is placed by hand
            if "band" in saved
            else {"name": saved.get("criterion", "youden"), "params": saved.get("params", {})}
        ),
        split_version=a.state.config["split"]["active_version"],
        seed=a.state.config["seed"],
        data_sha256=a.doc["dataset"]["sha256"],
        validation_metrics=validation,
    )


def render_json(data: ReportData, request: Request) -> str:
    s = data.sections
    # rendering the HTML report sets its glossary (exactly the metrics its body names) and
    # tells which numbers it prints
    printed = printed_numbers(data)
    caveats = build_caveats(data)
    summary = s["summary"] or {}
    repro = s["reproducibility"] or {}
    doc = {
        "schema_version": 1,
        "report": {
            "dataset": summary.get("dataset"),
            "date": summary.get("date"),
            "author": summary.get("author"),
            "ecw_version": __version__,
            "mode": data.mode,
            "sections": data.included(),
            "notes": dict(data.options.notes),
        },
        "classifier": classifier(request, data),
        "summary": {
            "recommended": summary.get("recommended"),
            "headline": summary.get("headline"),
            "verdict": summary.get("verdict"),
        },
        "sentences": {k: section_sentence(k, s, data.mode) for k in data.included()},
        "caveats": [c.to_json() for c in caveats],
        "test_log": (s["test_log"] or {}).get("entries", []),
        "settings": repro.get("settings"),
        "versions": {"ecw": repro.get("app_version"), "libraries": repro.get("libraries")},
        "numbers": numeric_leaves(s, data.included(), printed),
    }
    return json.dumps(doc, allow_nan=False, indent=1)
