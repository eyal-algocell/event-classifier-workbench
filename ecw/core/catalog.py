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
