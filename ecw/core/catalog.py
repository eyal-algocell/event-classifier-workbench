"""The metric catalog (spec §6): load ``metrics.yaml`` and evaluate its expressions.

The YAML file is the single source of truth for metric names, explanations and
formulas; the UI, the report and the tests read it through this module.
"""

from __future__ import annotations

import ast
import math
import operator
from functools import cache
from importlib import resources
from typing import Any

import yaml

FIELDS = ("name", "meaning", "formula", "your_data", "when_it_matters", "pitfall")

_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
_FUNCS = {"sqrt": math.sqrt}


@cache
def load_catalog() -> dict[str, dict[str, Any]]:
    text = resources.files("ecw.core").joinpath("data/metrics.yaml").read_text(encoding="utf-8")
    data: dict[str, dict[str, Any]] = yaml.safe_load(text)
    return data


def evaluate(expr: str, *, tp: float, fp: float, fn: float, tn: float, beta: float = 1.0) -> float:
    """Evaluate a catalog ``expr``: arithmetic on TP, FP, TN, FN, P, N, beta and sqrt only.

    Division by zero gives NaN, as the engine reports undefined metrics.
    """
    names = {"TP": tp, "FP": fp, "FN": fn, "TN": tn, "P": tp + fn, "N": fp + tn, "beta": beta}

    def ev(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id in names:
            return float(names[node.id])
        if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Div) and right == 0:
                return math.nan
            return float(_BINOPS[type(node.op)](left, right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -ev(node.operand)
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in _FUNCS
            and len(node.args) == 1
            and not node.keywords
        ):
            return float(_FUNCS[node.func.id](ev(node.args[0])))
        raise ValueError(f"unsupported expression element: {ast.dump(node)[:60]}")

    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as e:
        raise ValueError(f"not an arithmetic expression: {expr!r}") from e
    return ev(tree)


_UNDEFINED = {
    "precision": "not defined here: no events were classified true",
    "npv": "not defined here: no events were classified false",
    "mcc": "not defined here: a row or column of the confusion matrix is empty",
    "tpr": "not defined here: there are no true events",
    "fnr": "not defined here: there are no true events",
    "tnr": "not defined here: there are no false events",
    "fpr": "not defined here: there are no false events",
}


def _live_formula(expr: str, counts: dict[str, int]) -> str:
    """The catalog expression with live counts: 'TP / P' -> '91 / (91 + 9)'."""
    import re

    from ecw.core.format import format_count

    text = re.sub(r"\bP\b", "(TP + FN)", expr)
    text = re.sub(r"\bN\b", "(FP + TN)", text)
    return re.sub(r"\b(TP|FP|FN|TN)\b", lambda m: format_count(counts[m.group(1)]), text)


def your_data(
    metric: str, *, tp: int, fp: int, fn: int, tn: int, mode: str, beta: float = 1.0
) -> tuple[str, str]:
    """(formula with live counts and value, sentence in event terms) for one metric."""
    from ecw.core.format import format_count, format_rate
    from ecw.core.metrics import compute

    entry = load_catalog()[metric]
    m = compute(tp, fp, fn, tn, beta=beta)
    fmt_mode = "guided" if mode == "guided" else "expert"
    value = m.get(metric, math.nan)
    shown = format_rate(value, fmt_mode)  # type: ignore[arg-type]
    counts = {"TP": tp, "FP": fp, "FN": fn, "TN": tn}
    line = f"{_live_formula(entry['expr'], counts)} = {shown}" if "expr" in entry else shown
    if isinstance(value, float) and math.isnan(value):
        return line, _UNDEFINED.get(metric, "not defined for these counts")
    P, N = tp + fn, fp + tn
    fields = {
        "TP": format_count(tp),
        "FP": format_count(fp),
        "TN": format_count(tn),
        "FN": format_count(fn),
        "P": format_count(P),
        "N": format_count(N),
        "total": format_count(P + N),
        "TP_FP": format_count(tp + fp),
        "TN_FN": format_count(tn + fn),
        "TP_TN": format_count(tp + tn),
        "tpr_pct": format_rate(m["tpr"], "guided"),
        "tnr_pct": format_rate(m["tnr"], "guided"),
        "fpr_pct": format_rate(m["fpr"], "guided"),
        "precision_pct": format_rate(m["precision"], "guided"),
        "prevalence_pct": format_rate(m["prevalence"], "guided"),
        "value": shown,
        "beta": f"{beta:g}",
        "alpha_pct": "",
    }
    return line, str(entry["your_data"]).format(**fields)
