"""Tutorial state checks (spec §13.1, REQ-13.1-04, SPEC_NOTES N52; M11-T02).

A predicate names a value in the tutorial view of the session by a path such as
``ranking[0].feature`` or ``models[-1].family`` and tests it with one operator. Paths are
checked against ``VIEW_SCHEMA`` when a tutorial file loads, so a typo fails the file,
not a learner halfway through. Nothing here evaluates code: paths are parsed by a small
grammar (names and integer indices) and resolved by dictionary and list lookups.
"""

from __future__ import annotations

import math
import re
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ecw.tutorials.loader import Answer, Predicate

LEAF = "leaf"

_METRICS = {k: LEAF for k in (
    "tpr", "fpr", "tnr", "fnr", "precision", "npv", "accuracy", "balanced_accuracy", "f1",
    "mcc", "youden_j", "precision_deployment",
)}  # fmt: skip

# The shape of the view the API builds for tutorials (ecw.api.routes.tutorials). A dict
# is an object, a one-element list is a list of that object, LEAF is a value.
VIEW_SCHEMA: dict[str, Any] = {
    "screen": LEAF,
    "mode": LEAF,
    "dataset": {"id": LEAF, "rows": LEAF, "mapped": LEAF},
    "ranking": [{"feature": LEAF, "auc": LEAF, "direction": LEAF}],
    "feature": LEAF,
    "threshold": {
        "feature": LEAF,
        "form": LEAF,
        "criterion": LEAF,
        "value": LEAF,
        "metrics": _METRICS,
        # the Validation part's metrics at the same threshold, once a split is confirmed
        "validation": _METRICS,
        "counts": {"tp": LEAF, "fp": LEAF, "fn": LEAF, "tn": LEAF},
        # as the confusion-matrix sentence states them (ecw.core.format)
        "false_alarms_per_1000": LEAF,
        "caught_per_100": LEAF,
        "pr_promoted": LEAF,  # the precision-recall curve leads (rare events, spec §5.2)
        "accuracy_trap": LEAF,  # the "accuracy is misleading" note is shown (spec §6.3)
        "band": {"mode": LEAF, "a": LEAF, "b": LEAF},
    },
    "prevalence": LEAF,
    "split": {"confirmed": LEAF, "mode": LEAF},
    "stability": {"verdict": LEAF, "low": LEAF, "high": LEAF},
    # how many Test evaluations, and the last one's numbers
    "test_log": {"count": LEAF, "tpr": LEAF, "fpr": LEAF},
    # per model: features with a negative weight, and the model's warning keys (lists,
    # tested with `contains`)
    "models": [{"name": LEAF, "family": LEAF, "negative_features": LEAF, "warnings": LEAF}],
    # the Combine screen's comparison of the best model with the best single feature
    "comparison": {"verdict": LEAF, "significant": LEAF, "gain_per_100": LEAF},
    # the Load screen's checks: warnings not yet acknowledged (and errors), rows without a
    # label (V4), duplicate rows (V10), placeholder columns confirmed as missing (V7)
    "findings": {
        "unresolved": LEAF,
        "missing_label_rows": LEAF,
        "duplicate_rows": LEAF,
        "placeholders_missing": LEAF,
    },
}

_SEGMENT = re.compile(r"([a-z_][a-z0-9_]*)((?:\[-?\d+\])*)")
_INDEX = re.compile(r"\[(-?\d+)\]")


class UnknownPath(ValueError):
    """A path that does not name a value in the tutorial view."""


def _parse(path: str) -> list[str | int]:
    parts: list[str | int] = []
    if not path:
        raise UnknownPath("empty path")
    for seg in path.split("."):
        m = _SEGMENT.fullmatch(seg)
        if m is None:
            raise UnknownPath(f"{path!r}: cannot read {seg!r}")
        parts.append(m.group(1))
        parts.extend(int(i) for i in _INDEX.findall(m.group(2)))
    return parts


def check_path(path: str) -> None:
    """Raise ``UnknownPath`` unless ``path`` names a leaf of ``VIEW_SCHEMA``."""
    node: Any = VIEW_SCHEMA
    for part in _parse(path):
        if isinstance(part, int):
            if not isinstance(node, list):
                raise UnknownPath(f"{path!r}: not a list at [{part}]")
            node = node[0]
        else:
            if not isinstance(node, dict) or part not in node:
                raise UnknownPath(f"{path!r}: no field {part!r}")
            node = node[part]
    if node != LEAF:
        raise UnknownPath(f"{path!r} names a group, not a value")


def resolve(view: dict[str, Any], path: str) -> Any:
    """The value at ``path``, or None where any step of the way is missing."""
    node: Any = view
    for part in _parse(path):
        if isinstance(part, int):
            if not isinstance(node, list) or not -len(node) <= part < len(node):
                return None
            node = node[part]
        else:
            if not isinstance(node, dict):
                return None
            node = node.get(part)
    return node


def _is_number(v: Any) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool)


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a is b
    if _is_number(a) and _is_number(b):
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)
    return bool(a == b)


def evaluate(pred: Predicate, view: dict[str, Any]) -> bool:
    value = resolve(view, pred.path)
    op = pred.operator
    if op == "exists":
        return (value is not None) is pred.exists
    if op == "equals":
        return _same(value, pred.equals)
    if op == "in":
        return any(_same(value, v) for v in pred.in_ or [])
    if op == "contains":
        return isinstance(value, list) and any(_same(v, pred.contains) for v in value)
    if not _is_number(value):
        return False
    if op == "approx":
        assert pred.approx is not None and pred.tol is not None
        return bool(abs(value - pred.approx) <= pred.tol)
    if op == "gte":
        return bool(value >= pred.gte)
    return bool(value <= pred.lte)


_NUMBER = re.compile(r"[-−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|[-−]?\.\d+")


def _read_number(text: str) -> float | None:
    """A number as the app displays it: ``0.891``, ``89.1%``, ``1,000``."""
    t = text.strip()
    percent = t.endswith("%")
    if percent:
        t = t[:-1].strip()
    if _NUMBER.fullmatch(t) is None:
        return None
    x = float(t.replace(",", "").replace("−", "-"))
    return x / 100 if percent else x


def check_answer(answer: Answer, text: str, view: dict[str, Any]) -> bool:
    """Whether the user's typed ``text`` answers the checkpoint."""
    expected = resolve(view, answer.path) if answer.path is not None else answer.equals
    if expected is None:
        return False
    if _is_number(expected):
        got = _read_number(text)
        if got is None:
            return False
        candidates = [got]
        # a rate (a float in [0, 1]) typed as the percentage the screen shows, without "%"
        if isinstance(expected, float) and 0.0 <= expected <= 1.0 and 1.0 < got <= 100.0:
            candidates.append(got / 100)
        if answer.tol is not None:
            return any(abs(g - expected) <= answer.tol for g in candidates)
        return any(math.isclose(g, expected, rel_tol=1e-9, abs_tol=1e-12) for g in candidates)
    if isinstance(expected, bool):
        return text.strip().casefold() == str(expected).casefold()
    return text.strip().casefold() == str(expected).strip().casefold()
