"""M10-T08: JSON report (REQ-11.1-03)."""

from __future__ import annotations

import datetime as dt
import json
import math
from typing import Any

import jsonschema
from fastapi.testclient import TestClient

from ecw.report.data import ReportData, ReportOptions, build_report_data
from ecw.report.html import render_html
from ecw.report.json_report import SCHEMA, numeric_leaves, render_json
from tests.report.scenarios import request_for, standard
from tests.report.test_numbers_match import _at, _Nums

CLOCK = dt.datetime(2026, 11, 27, 9, 30, tzinfo=dt.UTC)


def _report(client: TestClient) -> tuple[dict[str, Any], str, ReportData]:
    request = request_for(client)
    data = build_report_data(request, ReportOptions(author="A"), lambda: CLOCK)
    text = render_json(data, request)
    return json.loads(text), text, data


def _walk(node: Any, path: str, out: dict[str, Any]) -> None:
    """Independent walk of the report data: every number that is not a bool."""
    if isinstance(node, dict):
        for k, v in node.items():
            _walk(v, f"{path}.{k}" if path else str(k), out)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _walk(v, f"{path}.{i}", out)
    elif isinstance(node, (int, float)) and not isinstance(node, bool):
        out[path] = node


def test_schema_and_numbers(client: TestClient) -> None:
    a = standard(client, "D07", n_model_features=2)
    doc, text, data = _report(client)
    jsonschema.validate(doc, json.loads(SCHEMA.read_text(encoding="utf-8")))
    export = client.get(f"/api/model/{a.model}/export", params={"format": "json"}).json()
    assert doc["classifier"] == export
    want: dict[str, Any] = {}
    for section in data.included():
        _walk(data.sections[section], section, want)
    got = {n["key"]: n for n in doc["numbers"]}
    assert set(got) == set(want) | set(_undefined_printed(data))
    for key, v in want.items():
        n = got[key]
        assert n["section"] == key.split(".")[0]
        if isinstance(v, float) and not math.isfinite(v):
            assert n["value"] is None and n["reason"]
        else:
            assert n["value"] == v  # full precision, the engine's own value
    for field in ("test_log", "caveats", "settings", "versions"):
        assert field in doc
    assert doc["test_log"] == client.get("/api/test-log").json()["entries"]
    assert doc["settings"] == client.get("/api/session").json()["config"]
    assert "NaN" not in text and "Infinity" not in text


def test_classifier_for_a_recommended_feature(client: TestClient) -> None:
    a = standard(client, "D07", model=False)
    doc, _, _ = _report(client)
    t = client.get("/api/threshold", params={"feature": a.feature}).json()
    c = doc["classifier"]
    assert c["kind"] == "threshold" and c["features"] == [a.feature]
    assert c["model"] == {"direction": t["direction"], "threshold": t["threshold"]}
    assert c["criterion"] == {"name": "target_fpr", "params": {"alpha": 0.01}}
    validation = {m["key"]: m["value"] for m in t["parts"]["Validation"]}
    assert c["validation_metrics"] == validation


def test_non_finite_numbers_become_null_with_a_reason() -> None:
    leaves = numeric_leaves(
        {"a": {"x": float("nan"), "y": [1, float("inf"), -float("inf")], "z": True, "w": 0.5}},
        ["a"],
    )
    by_key = {n["key"]: n for n in leaves}
    assert by_key["a.x"] == {"section": "a", "key": "a.x", "value": None, "reason": "not a number"}
    assert by_key["a.y.1"]["value"] is None and by_key["a.y.1"]["reason"] == "infinite"
    assert by_key["a.y.2"]["reason"] == "infinite"
    assert by_key["a.w"] == {"section": "a", "key": "a.w", "value": 0.5, "reason": None}
    assert "a.z" not in by_key


def _undefined_printed(data: ReportData) -> list[str]:
    """Number keys the HTML report prints as "—" (None in the report data), found by
    parsing the rendered HTML: an interval's two ends are listed separately."""
    p = _Nums()
    p.feed(render_html(data))
    out = []
    for key, fmt, _ in p.tagged:
        value = _at(data.sections, key)
        if fmt.startswith("ci-"):
            ends = [None, None] if value is None else value
            out += [f"{key}.{i}" for i, v in enumerate(ends) if v is None]
        elif value is None:
            out.append(key)
    return out


def test_undefined_numbers_are_null_with_a_reason() -> None:
    sections = {
        "a": {"p": None, "ci": None, "ci2": [0.1, None], "label": None, "w": 0.5},
    }
    printed = {"a.p": "rate", "a.ci": "ci-rate", "a.ci2": "ci-rate", "a.w": "rate"}
    by_key = {n["key"]: n for n in numeric_leaves(sections, ["a"], printed)}
    undefined = {"section": "a", "value": None, "reason": "undefined"}
    for key in ("a.p", "a.ci.0", "a.ci.1", "a.ci2.1"):
        assert by_key[key] == {**undefined, "key": key}
    assert by_key["a.ci2.0"]["value"] == 0.1
    assert by_key["a.w"] == {"section": "a", "key": "a.w", "value": 0.5, "reason": None}
    assert "a.label" not in by_key  # a None the report does not print as a number


def test_every_printed_undefined_number_is_in_the_export(client: TestClient) -> None:
    standard(client, "D17")
    request = request_for(client)
    data = build_report_data(request, ReportOptions(), lambda: CLOCK)
    doc = json.loads(render_json(data, request))
    jsonschema.validate(doc, json.loads(SCHEMA.read_text(encoding="utf-8")))
    got = {n["key"]: n for n in doc["numbers"]}
    undefined = _undefined_printed(data)
    assert any(k.startswith("errors.slices.") for k in undefined)  # D17 has such a slice
    for key in undefined:
        assert got[key]["value"] is None and got[key]["reason"] == "undefined", key
    # Nones that are not printed numbers stay out
    assert "summary.author" not in got
    assert not [k for k in got if k.endswith((".sentinel", ".badge", ".message"))]
