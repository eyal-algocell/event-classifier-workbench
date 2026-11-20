"""Generate a standard-library Python module that evaluates an exported classifier.

The module exposes ``score(row)`` and ``predict(row)``, where ``row`` maps feature names
to numbers (``None`` or NaN for missing). Linear scores are summed term by term in the
same order as ECW's engine (N32).
"""

from __future__ import annotations

from typing import Any

from ecw.core.export import register_exporter

HEADER = '''"""ECW classifier ({kind}), generated from the JSON definition with sha256
{sha}

Do not edit: regenerate from the JSON definition instead.
Missing values: {policy}
"""

import math

FEATURES = {features!r}


def _value(row, name):
    v = row.get(name)
    return math.nan if v is None else float(v)
'''


def _f(v: Any) -> str:
    if v == "inf":
        return "math.inf"
    if v == "-inf":
        return "-math.inf"
    return repr(float(v))


def _cmp(var: str, op: str, t: Any) -> str:
    return f"(not math.isnan({var}) and {var} {op} {_f(t)})"


def _linear(m: dict[str, Any], features: list[str]) -> str:
    lines = ["", "", "def _u(row):", "    u = {}", "    raw = {}"]
    for f in features:
        t = m["transforms"][f]
        lines.append(f"    x = _value(row, {f!r})")
        if t["kind"] == "log":
            c = _f(t["params"]["c"])
            lines += [
                "    if not math.isnan(x):",
                f"        z = x + {c}",
                "        x = math.log(z) if z > 0 else (-math.inf if z == 0 else math.nan)",
            ]
        elif t["kind"] == "signed_sqrt":
            lines += [
                "    if not math.isnan(x):",
                "        x = math.copysign(math.sqrt(abs(x)), x)",
            ]
        elif t["kind"] == "clip":
            lo, hi = _f(t["params"]["low"]), _f(t["params"]["high"])
            lines += ["    if not math.isnan(x):", f"        x = min(max(x, {lo}), {hi})"]
        lines += [
            f"    raw[{f!r}] = x",
            f"    u[{f!r}] = {_f(m['medians'][f])} if math.isnan(x) else x",
        ]
    lines += [
        "    return u, raw",
        "",
        "",
        "def score(row):",
        "    u, raw = _u(row)",
        f"    s = {_f(m['intercept'])}",
    ]
    for t in m["terms"]:
        c, fs = _f(t["coef"]), t["features"]
        if t["kind"] == "linear":
            lines.append(f"    s = s + {c} * u[{fs[0]!r}]")
        elif t["kind"] == "product":
            lines.append(f"    s = s + {c} * (u[{fs[0]!r}] * u[{fs[1]!r}])")
        elif t["kind"] == "square":
            lines.append(f"    s = s + {c} * (u[{fs[0]!r}] * u[{fs[0]!r}])")
        else:
            lines.append(f"    s = s + {c} * (1.0 if math.isnan(raw[{fs[0]!r}]) else 0.0)")
    lines += [
        "    return s",
        "",
        "",
        "def predict(row):",
        f"    return score(row) >= {_f(m['threshold'])}",
    ]
    return "\n".join(lines) + "\n"


def _rules(m: dict[str, Any], features: list[str]) -> str:
    lines = ["", "", "def predict(row):"]
    impute = m.get("impute") or {}
    for i, f in enumerate(features):
        lines.append(f"    v{i} = _value(row, {f!r})")
        if f in impute:
            lines.append(f"    v{i} = {_f(impute[f])} if math.isnan(v{i}) else v{i}")
    var = {f: f"v{i}" for i, f in enumerate(features)}
    clauses = []
    for clause in m["clauses"]:
        clauses.append(
            "("
            + " and ".join(_cmp(var[c["feature"]], c["op"], c["threshold"]) for c in clause)
            + ")"
        )
    lines.append(f"    return {' or '.join(clauses) if clauses else 'False'}")
    lines += ["", "", "def score(row):", "    return 1.0 if predict(row) else 0.0"]
    return "\n".join(lines) + "\n"


def _threshold(m: dict[str, Any], features: list[str]) -> str:
    op = ">=" if m["direction"] == "upper" else "<="
    return (
        "\n".join(
            [
                "",
                "",
                "def predict(row):",
                f"    x = _value(row, {features[0]!r})",
                f"    return {_cmp('x', op, m['threshold'])}",
                "",
                "",
                "def score(row):",
                "    return 1.0 if predict(row) else 0.0",
            ]
        )
        + "\n"
    )


def _band(m: dict[str, Any], features: list[str]) -> str:
    inside = f"({_cmp('x', '>=', m['a'])} and {_cmp('x', '<=', m['b'])})"
    body = (
        inside
        if m["mode"] == "inside"
        else (f"({_cmp('x', '<', m['a'])} or {_cmp('x', '>', m['b'])})")
    )
    return (
        "\n".join(
            [
                "",
                "",
                "def predict(row):",
                f"    x = _value(row, {features[0]!r})",
                f"    return {body}",
                "",
                "",
                "def score(row):",
                "    return 1.0 if predict(row) else 0.0",
            ]
        )
        + "\n"
    )


@register_exporter("python")
def generate(d: dict[str, Any]) -> str:
    feats = list(d["features"])
    body = {"linear": _linear, "rules": _rules, "threshold": _threshold, "band": _band}[d["kind"]]
    head = HEADER.format(
        kind=d["kind"], sha=d["sha256"], policy=d["missing_policy"], features=feats
    )
    return head + body(d["model"], feats)
