"""Deployable classifier definitions (spec §8.5): JSON is canonical; code generators are
exporters registered against it (N06). The schema is a contract; changing it is a
stop-and-ask item."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable
from importlib import resources
from typing import Any

from ecw import __version__
from ecw.core.deploy import LinearModel, Term
from ecw.core.preprocess import Transform
from ecw.core.rule_model import Condition, RuleModel
from ecw.core.rules import BandRule, ThresholdRule

SCHEMA: dict[str, Any] = json.loads(
    resources.files("ecw.core.export").joinpath("schema.json").read_text(encoding="utf-8")
)
EXPORTERS: dict[str, Callable[[dict[str, Any]], str]] = {}


def register_exporter(
    name: str,
) -> Callable[[Callable[[dict[str, Any]], str]], Callable[[dict[str, Any]], str]]:
    def deco(fn: Callable[[dict[str, Any]], str]) -> Callable[[dict[str, Any]], str]:
        EXPORTERS[name] = fn
        return fn

    return deco


def available_formats() -> list[str]:
    return sorted(EXPORTERS)


def _num(v: float) -> float | str:
    if math.isinf(v):
        return "inf" if v > 0 else "-inf"
    return float(v)


def _from_num(v: float | str) -> float:
    if isinstance(v, str):
        return {"inf": math.inf, "-inf": -math.inf}[v]
    return float(v)


def _model_block(model: Any) -> tuple[str, dict[str, Any], str]:
    if isinstance(model, LinearModel):
        return (
            "linear",
            {
                "transforms": {f: t.to_json() for f, t in model.transforms.items()},
                "medians": {f: float(v) for f, v in model.medians.items()},
                "terms": [
                    {"kind": t.kind, "features": list(t.features), "coef": float(t.coef)}
                    for t in model.terms
                ],
                "intercept": float(model.intercept),
                "threshold": _num(model.threshold),
                "direction": "upper",
            },
            (
                "A missing value is replaced by its Train median (after the transform) before "
                "scoring."
            ),
        )
    if isinstance(model, RuleModel):
        return (
            "rules",
            {
                "clauses": [
                    [
                        {"feature": c.feature, "op": c.op, "threshold": _num(c.threshold)}
                        for c in clause
                    ]
                    for clause in model.clauses
                ],
                "impute": model.impute,
            },
            (
                "A missing value is replaced by its Train median."
                if model.impute
                else "A comparison with a missing value is false."
            ),
        )
    if isinstance(model, ThresholdRule):
        return (
            "threshold",
            {"direction": model.direction, "threshold": _num(model.threshold)},
            "A comparison with a missing value is false.",
        )
    if isinstance(model, BandRule):
        return (
            "band",
            {"mode": model.mode, "a": _num(model.a), "b": _num(model.b)},
            "A comparison with a missing value is false.",
        )
    raise TypeError(f"cannot export {type(model).__name__}")


def export_definition(
    model: Any,
    *,
    features: list[str] | tuple[str, ...] | None = None,
    criterion: dict[str, Any] | None = None,
    split_version: int | None = None,
    seed: int | None = None,
    data_sha256: str | None = None,
    validation_metrics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if isinstance(model, LinearModel) and not math.isfinite(model.threshold):
        raise ValueError("freeze the model threshold on Validation before exporting")
    kind, block, policy = _model_block(model)
    feats = list(features) if features is not None else list(getattr(model, "features", []))
    d: dict[str, Any] = {
        "schema_version": 1,
        "kind": kind,
        "features": feats,
        "model": block,
        "criterion": criterion,
        "split_version": split_version,
        "seed": seed,
        "data_sha256": data_sha256,
        "validation_metrics": validation_metrics,
        "missing_policy": policy,
        "ecw_version": __version__,
    }
    canonical = json.dumps(d, sort_keys=True, allow_nan=False, separators=(",", ":"))
    d["sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return d


def load_definition(d: dict[str, Any]) -> Any:
    m, kind = d["model"], d["kind"]
    if kind == "threshold":
        return ThresholdRule(m["direction"], _from_num(m["threshold"]))
    if kind == "band":
        return BandRule(m["mode"], _from_num(m["a"]), _from_num(m["b"]))
    if kind == "rules":
        clauses = [
            [Condition(c["feature"], c["op"], _from_num(c["threshold"])) for c in cl]
            for cl in m["clauses"]
        ]
        return RuleModel(clauses, tuple(d["features"]), m.get("impute"))
    if kind == "linear":
        return LinearModel(
            tuple(d["features"]),
            {f: Transform.from_json(t) for f, t in m["transforms"].items()},
            {f: float(v) for f, v in m["medians"].items()},
            tuple(Term(t["kind"], tuple(t["features"]), float(t["coef"])) for t in m["terms"]),
            float(m["intercept"]),
            _from_num(m["threshold"]),
        )
    raise ValueError(f"unknown kind {kind!r}")


@register_exporter("json")
def to_json(d: dict[str, Any]) -> str:
    return json.dumps(d, indent=2, allow_nan=False) + "\n"


from ecw.core.export import python_snippet as _python  # noqa: E402,F401  (registers "python")
