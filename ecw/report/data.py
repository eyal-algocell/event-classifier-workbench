"""The report's content (spec §11.2), gathered from the same route functions the screens
call, so every number is the object the API returns for this session (spec §14.7).

Nothing here computes a statistic. Results the session has already cached (ranking,
curves, thresholds, comparison, B = 2,000 bootstrap) are reused as they are; anything not
yet computed goes through the same cache, so a later API call reuses it in turn.

Section contents are plain JSON-ready dicts: the HTML, PDF and JSON writers read them,
and `sentences` and `caveats` turn them into text.
"""

from __future__ import annotations

import copy
import datetime as dt
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from importlib import metadata
from typing import Any

from fastapi import Request

from ecw import __version__
from ecw.api.deps import workspace
from ecw.api.errors import ApiError
from ecw.api.routes.analysis import errors as errors_route
from ecw.api.routes.analysis import slices as slices_route
from ecw.api.routes.catalog import catalog as catalog_route
from ecw.api.routes.dataset import dataset_response
from ecw.api.routes.models import feature_rule, list_models, with_context
from ecw.api.routes.models import test_log as test_log_route
from ecw.api.routes.single import (
    DistributionBody,
    RocBody,
    current_operating_point,
    part_distribution,
    ranking,
)
from ecw.api.routes.single import roc as roc_route
from ecw.api.routes.split import SplitBody, post_split
from ecw.api.routes.uncertainty import refined_uncertainty
from ecw.api.workspace import Active
from ecw.core.format import format_threshold

SECTION_KEYS = (
    "summary",
    "data",
    "split",
    "screening",
    "operating_point",
    "models",
    "errors",
    "test_log",
    "glossary",
    "reproducibility",
)
SECTION_TITLES = {
    "summary": "1. Summary",
    "data": "2. Data",
    "split": "3. Split",
    "screening": "4. Feature screening",
    "operating_point": "5. Operating point",
    "models": "6. Combined models",
    "errors": "7. Errors",
    "test_log": "8. Test evaluation log",
    "glossary": "9. Glossary",
    "reproducibility": "10. Reproducibility",
}
# spec §11.3: only sections 4, 6, 7 and 9 may be dropped
OPTIONAL_SECTIONS = frozenset({"screening", "models", "errors", "glossary"})
LIBRARIES = (
    "numpy",
    "scipy",
    "pandas",
    "scikit-learn",
    "fastapi",
    "uvicorn",
    "jinja2",
    "pypdf",
    "playwright",
    "pyyaml",
    "openpyxl",
)
TOP_FEATURES = 10
TOP_CURVES = 3
CONFIDENT_ERRORS = 10
NOT_EVALUATED = "not evaluated on test"


class ReportOptionError(ValueError):
    pass


@dataclass(frozen=True)
class ReportOptions:
    author: str = ""
    sections_off: frozenset[str] = frozenset()
    notes: dict[str, str] = field(default_factory=dict)
    feature: str | None = None  # operating point feature; default follows the summary

    def __post_init__(self) -> None:
        fixed = set(self.sections_off) - OPTIONAL_SECTIONS
        if fixed:
            raise ReportOptionError(
                f"sections {sorted(fixed)} are always included; only "
                f"{sorted(OPTIONAL_SECTIONS)} can be dropped"
            )
        unknown = set(self.notes) - set(SECTION_KEYS)
        if unknown:
            raise ReportOptionError(f"unknown sections for notes: {sorted(unknown)}")


@dataclass
class ReportData:
    sections: dict[str, dict[str, Any] | None]
    options: ReportOptions
    mode: str  # the session's number format (spec §10.3)

    def included(self) -> list[str]:
        """Section keys in order, without dropped or not-applicable ones."""
        return [
            k
            for k in SECTION_KEYS
            if k not in self.options.sections_off and self.sections.get(k) is not None
        ]


def build_report_data(
    request: Request, options: ReportOptions, clock: Callable[[], dt.datetime]
) -> ReportData:
    a = workspace(request).require()
    config = a.state.config
    split_on = config["split"]["active_version"] is not None
    screening = _screening(request)
    models = _models(request) if config["models"] else None
    log = test_log_route(request)
    recommended, headline = _recommended(a, log["entries"], models)
    feature = options.feature or _op_feature(a, recommended, ranking(request)["rows"])
    op = _operating_point(request, a, feature)
    recommended["rule"] = _rule_text(request, recommended, op, models)
    if headline["evaluated"]:
        last = log["entries"][-1]
        headline["current"] = _still_current(a, last, recommended)
        if not headline["current"] and recommended["kind"] == "feature":
            # page 1 pairs the Test numbers with the rule they were measured for
            recommended["rule"] = str(last["config"].get("rule", recommended["rule"]))
    recommended["label"] = _label(recommended, models)
    data = _data(a)
    sections: dict[str, dict[str, Any] | None] = {
        "summary": {
            "verdict": models["comparison"]["verdict"] if models and models["comparison"] else None,
            "recommended": recommended,
            "headline": headline,
            "caveats": [],  # filled by ecw.report.caveats
            "dataset": a.doc["dataset"]["name"],
            "date": clock().isoformat(),
            "author": options.author,
        },
        "data": data,
        "split": _split(request, a),
        "screening": screening,
        "operating_point": op,
        "models": models,
        "errors": _errors(request, recommended, feature, split_on),
        "test_log": log,
        "glossary": None,  # needs the metrics used, below
        "reproducibility": {
            "app_version": __version__,
            "libraries": {name: _version(name) for name in LIBRARIES},
            "seed": config["seed"],
            "settings": copy.deepcopy(config),
            "sha256": data["sha256"],
        },
    }
    sections["glossary"] = _glossary(_metrics_used(sections))
    return ReportData(sections, options, config["ui_mode"])


# --- sections --------------------------------------------------------------------------


def _data(a: Active) -> dict[str, Any]:
    d = dataset_response(a)
    return {
        "file_name": a.doc["dataset"]["original_name"],
        "sha256": a.doc["dataset"]["sha256"],
        "rows": d["dataset"]["rows"],
        # a list, not a dict: label values may hold "." and become no part of a key path
        "class_counts": [{"value": k, "count": v} for k, v in d["label_counts"].items()],
        "mapping": d["mapping"],
        "handling": d["handling_summary"],
        "warnings": d["findings"],
    }


def _split(request: Request, a: Active) -> dict[str, Any]:
    cfg = a.state.config["split"]["config"]
    if cfg is None:
        return {"confirmed": False, "mode": None, "proportions": None, "seed": None,
                "parts": None, "checks": None}  # fmt: skip
    body = SplitBody(
        mode=cfg["mode"],
        proportions=[cfg["train"], cfg["validation"], cfg["test"]],
        seed=cfg["seed"],
        k=cfg["k"],
        preview=True,
    )
    out = post_split(body, request)
    return {
        "confirmed": True,
        "version": a.state.config["split"]["active_version"],
        "mode": cfg["mode"],
        "proportions": [cfg["train"], cfg["validation"], cfg["test"]],
        "seed": cfg["seed"],
        "parts": out["parts"],
        "checks": out["checks"],
    }


def _screening(request: Request) -> dict[str, Any]:
    r = ranking(request)
    usable = [row["feature"] for row in r["rows"] if not row.get("excluded")]
    return {
        "part": r["part"],
        "rows": r["rows"][:TOP_FEATURES],
        "roc": {f: roc_route(RocBody(feature=f), request) for f in usable[:TOP_CURVES]},
    }


def _models(request: Request) -> dict[str, Any]:
    m = list_models(request)
    return {"models": m["models"], "comparison": m["comparison"]}


def _operating_point(request: Request, a: Active, feature: str) -> dict[str, Any]:
    t = current_operating_point(feature, request)  # the committed band, else the threshold
    saved = a.state.config["features"].get(feature) or {}
    band = t["form"] == "band"
    return {
        "feature": feature,
        "criterion": "band" if band else saved.get("criterion", t["criterion"]),
        "params": {} if band else saved.get("params", t.get("params", {})),
        "threshold": t,
        "distribution": part_distribution(DistributionBody(feature=feature), request),
        "roc": roc_route(RocBody(feature=feature), request),
        "uncertainty": refined_uncertainty(a, feature),
    }


def _errors(
    request: Request, recommended: dict[str, Any], feature: str, split_on: bool
) -> dict[str, Any]:
    target = (
        f"model:{recommended['id']}"
        if recommended["kind"] == "model"
        else f"feature:{recommended['id']}"
    )
    part = "validation" if split_on else "all"

    def page(tab: str) -> dict[str, Any]:
        out: dict[str, Any] = errors_route(
            request, target, part=part, tab=tab, delta=0.25, offset=0, limit=CONFIDENT_ERRORS
        )
        return out

    fp, fn = page("fp"), page("fn")
    confident = sorted(
        fp["rows"] + fn["rows"],
        key=lambda r: (r["margin"] is None, -abs(r["margin"]) if r["margin"] is not None else 0),
    )[:CONFIDENT_ERRORS]
    return {
        "target": target,
        "part": fp["part"],
        "counts": {"fp": fp["counts"]["fp"], "fn": fp["counts"]["fn"]},
        "columns": fp["columns"],
        "most_confident": confident,
        "slices": slices_route(request, target, feature, part=part),
    }


def _recommended(
    a: Active, entries: list[dict[str, Any]], models: dict[str, Any] | None
) -> tuple[dict[str, Any], dict[str, Any]]:
    """What page 1 recommends: the configuration last evaluated on Test (the one the user
    chose to deploy); before any Test evaluation, the best model if it beats the best
    single feature on Validation, otherwise the best single feature's threshold."""
    if entries:
        last = entries[-1]
        target = last["results"]["target"]
        kind = "model" if "model" in target else "feature"
        rec = {"kind": kind, "id": target[kind], "config_name": last["config_name"]}
        headline = {
            "evaluated": True,
            "metrics": last["results"]["metrics"],
            "auc": last["results"].get("auc"),
            "config_name": last["config_name"],
            "split_version": last["split_version"],
            "n": last["n"],
        }
        return rec, headline
    headline = {"evaluated": False, "text": NOT_EVALUATED}
    comparison = (models or {}).get("comparison")
    if comparison:
        better = [
            r
            for r in comparison["rows"]
            if r["role"] == "model" and r.get("delta_tpr_ci") and (r["delta_tpr_ci"][0] or 0) > 0
        ]
        if better:
            best = max(better, key=lambda r: r.get("tpr_at_target_fpr") or 0)
            model_id = str(best["name"]).split(" ")[0]
            return {"kind": "model", "id": model_id, "config_name": None}, headline
    return {"kind": "feature", "id": None, "config_name": None}, headline


def _label(rec: dict[str, Any], models: dict[str, Any] | None) -> str:
    """How page 1's sentence names the recommendation: a model by id, family and size
    (its formula is in the box below), a feature rule by the rule itself."""
    if rec["kind"] == "model":
        for m in (models or {}).get("models", []):
            if m["id"] == rec["id"]:
                return f"model {m['id']} ({m['family']}, {len(m['features'])} features)"
    return str(rec["rule"])


def _rule_text(
    request: Request, rec: dict[str, Any], op: dict[str, Any], models: dict[str, Any] | None
) -> str:
    """The recommended rule as the screens print it (threshold rule, formula or rule list)."""
    if rec["kind"] == "feature":
        if rec["id"] == op["feature"]:
            return str(op["threshold"]["rule"])
        return str(current_operating_point(str(rec["id"]), request)["rule"])
    for m in (models or {}).get("models", []):
        if m["id"] == rec["id"]:
            text = m.get("formula") or m.get("rule")
            if m.get("formula"):
                return f"{text}; true when score ≥ {format_threshold(float(m['threshold']))}"
            return str(text)
    return str(rec["id"])


def _op_feature(a: Active, recommended: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    """The feature whose operating point the report shows: the recommended feature, else
    the best-ranked committed feature (searching the whole ranking, not only the top
    rows the report prints)."""
    if recommended["kind"] == "feature" and recommended["id"]:
        return str(recommended["id"])
    committed = a.state.config["features"]
    ranked = [str(r["feature"]) for r in rows if not r.get("excluded")]
    choice = next((f for f in ranked if f in committed), None)
    if choice is None:
        raise ApiError(
            409,
            "no_operating_point",
            "No feature with a committed operating point can be analysed.",
            "Set an operating point first",
        )
    if recommended["kind"] == "feature":
        recommended["id"] = choice
    return choice


def _still_current(a: Active, entry: dict[str, Any], rec: dict[str, Any]) -> bool:
    """Whether the configuration last evaluated on Test is still the current one: the
    logged configuration equals what an evaluation would log now (same rule or model,
    data, split and seed)."""
    ds = a.dataset()
    if rec["kind"] == "model":
        spec = next((m for m in a.state.config["models"] if m["id"] == rec["id"]), None)
        if spec is None:
            return False
        now = with_context(a, ds, {"model": spec})
    else:
        _, config = feature_rule(a, str(rec["id"]))
        now = with_context(a, ds, config)
    return bool(now == entry["config"])


# --- glossary and versions ----------------------------------------------------------------


def _metrics_used(sections: dict[str, dict[str, Any] | None]) -> set[str]:
    used: set[str] = set()
    if sections.get("screening"):
        used |= {"auc", "partial_auc", "ks", "tpr", "fpr", "youden_j"}
    op = sections.get("operating_point")
    if op:
        used |= {m["key"] for m in op["threshold"].get("metrics", [])}
        used |= {"auc", "average_precision"}
        if op["threshold"].get("deployment"):
            used.add("prevalence")
    if sections.get("models"):
        used |= {"auc", "partial_auc", "tpr", "fpr"}
    summary = sections.get("summary") or {}
    if summary.get("headline", {}).get("evaluated"):
        used |= {m["key"] for m in summary["headline"]["metrics"]}
    if sections.get("errors"):
        used |= {"tpr", "fpr"}
    return used


def _glossary(used: Iterable[str]) -> dict[str, Any]:
    cat = catalog_route()
    keys = [k for k in cat if k in set(used)]  # catalog order
    return {
        "entries": [
            {"key": k, **{f: cat[k][f] for f in ("name", "aliases", "meaning", "formula")}}
            for k in keys
        ]
    }


def _version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None
