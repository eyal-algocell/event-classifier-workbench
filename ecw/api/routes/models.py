"""Model endpoints (spec §7.4, §8): fit on Train, threshold frozen on Validation, the
comparison table on Validation, export, and the logged Test evaluation."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

import numpy as np
from fastapi import APIRouter, Request
from fastapi.responses import PlainTextResponse
from numpy.typing import NDArray
from pydantic import BaseModel

from ecw.api.deps import feature_index, workspace
from ecw.api.errors import ApiError
from ecw.api.jsonable import jsonable
from ecw.api.routes.single import (
    band_rule,
    committed_band,
    committed_threshold_body,
    counts_payload,
    pack,
    threshold_result,
)
from ecw.api.workspace import Active
from ecw.core.compare import Entry, compare
from ecw.core.criteria import CRITERIA, CriterionSpec
from ecw.core.dataset import Dataset
from ecw.core.deploy import LinearModel, Term, round_model
from ecw.core.direction import resolve_direction
from ecw.core.export import export_definition
from ecw.core.export.python_snippet import generate
from ecw.core.models.fitted import fit_and_freeze
from ecw.core.models.tree import fit_tree_rules
from ecw.core.preprocess import Preprocessor, out_of_domain
from ecw.core.roc import auc, confusion_curve
from ecw.core.rule_model import RuleModel
from ecw.core.rules import BandRule, ThresholdRule
from ecw.core.selection import check_limit, forward_stepwise, l1_path
from ecw.core.split import SplitResult
from ecw.core.twofeature import manual_line, manual_rule
from ecw.core.warnings import REPEAT_WARNING, log_out_of_domain

router = APIRouter(prefix="/api")
FAMILIES = ("logistic", "lda", "tree", "rules")


@dataclass(frozen=True)
class Fitted:
    model: LinearModel | RuleModel
    scores_fn: Any  # X -> scores (higher = more likely true)
    warnings: list[Any]
    settings: dict[str, Any]


def _split(a: Active, ds: Dataset) -> SplitResult:
    res = a.split_result(ds)
    if res is None:
        raise ApiError(
            409,
            "no_split",
            "Models need a confirmed split.",
            "Confirm a Train / Validation / Test split on the Split screen.",
        )
    return res


def _fit(a: Active, ds: Dataset, spec: dict[str, Any]) -> Fitted:
    res = _split(a, ds)
    cols = [feature_index(ds, f) for f in spec["features"]]
    tr, va = res.mask(0), res.mask(1)
    seed = a.state.config["seed"]
    key = {**a.data_key(), "split": res.config.to_json(), "model": spec, "seed": seed}

    def build() -> Fitted:
        Xtr, ytr = ds.X[tr][:, cols], ds.y[tr]
        settings = dict(spec.get("settings") or {})
        if spec["family"] == "manual_line":
            line = manual_line(
                tuple(settings["p1"]),
                tuple(settings["p2"]),
                positive_side=tuple(settings["positive_side"]),
                features=(spec["features"][0], spec["features"][1]),
            )
            return Fitted(line, line.score, [], settings)
        if spec["family"] == "manual_rule":
            f1, f2 = spec["features"]
            rm = manual_rule(
                f1,
                settings["op1"],
                float(settings["t1"]),
                f2,
                settings["op2"],
                float(settings["t2"]),
                combine=settings.get("combine", "AND"),
            )
            return Fitted(rm, lambda X: rm.predict(X).astype(np.float64), [], settings)
        if spec["family"] == "rules":
            rm = RuleModel.parse(str(settings.get("rule", "")), tuple(spec["features"]))
            return Fitted(rm, lambda X: rm.predict(X).astype(np.float64), [], settings)
        if spec["family"] == "tree":
            fit = fit_tree_rules(
                Xtr,
                ytr,
                list(spec["features"]),
                depth=int(settings.get("depth", 2)),
                min_leaf=settings.get("min_leaf", 1),
                class_weight=settings.get("class_weight"),
                seed=seed,
            )
            return Fitted(fit.rules, fit.score, [], settings)
        pre_opts = settings.pop("preprocess", None)
        crit = spec.get("criterion") or {"name": "youden", "params": {}}
        fm = fit_and_freeze(
            spec["family"],
            Xtr,
            ytr,
            ds.X[va][:, cols],
            ds.y[va],
            list(spec["features"]),
            CriterionSpec(crit["name"], dict(crit.get("params", {}))),
            seed=seed,
            settings=settings,
            pre_opts=pre_opts,
        )
        return Fitted(fm.model, fm.model.score, list(fm.warnings), dict(fm.settings))

    out: Fitted = a.state.cached("fit", key, build)
    return out


def _term_name(t: Term, model: LinearModel) -> str:
    def u(f: str) -> str:
        tf = model.transforms[f]
        if tf.kind == "log":
            c = tf.params.get("c", 0.0)
            return f"log({f} + {c:g})" if c else f"log({f})"
        if tf.kind == "signed_sqrt":
            return f"ssqrt({f})"
        if tf.kind == "clip":
            return f"clip({f})"
        return f

    if t.kind == "product":
        return f"{u(t.features[0])}·{u(t.features[1])}"
    if t.kind == "square":
        return f"{u(t.features[0])}²"
    if t.kind == "missing":
        return f"[{t.features[0]} missing]"
    return u(t.features[0])


def formula(model: LinearModel) -> str:
    parts = [f"{model.intercept:.6g}"]
    for t in model.terms:
        sign = "−" if t.coef < 0 else "+"
        parts.append(f"{sign} {abs(t.coef):.6g}·{_term_name(t, model)}")
    return "score = " + " ".join(parts)


def summary(a: Active, ds: Dataset, spec: dict[str, Any]) -> dict[str, Any]:
    fitted = _fit(a, ds, spec)
    res = _split(a, ds)
    va = res.mask(1)
    cols = [ds.features.index(f) for f in spec["features"]]
    Xva, yva = ds.X[va][:, cols], ds.y[va]
    pred = fitted.model.predict(Xva)
    s = fitted.scores_fn(Xva)
    tp = int((pred & (yva == 1)).sum())
    fp = int((pred & (yva != 1)).sum())
    P, N = int((yva == 1).sum()), int((yva != 1).sum())
    validation = {
        **counts_payload(tp, fp, P - tp, N - fp),
        "auc": jsonable(auc(confusion_curve(s, yva, "upper"))),
    }
    out: dict[str, Any] = {
        "id": spec["id"],
        "name": spec.get("name") or spec["id"],
        "family": spec["family"],
        "features": list(spec["features"]),
        "settings": jsonable(fitted.settings),
        "warnings": jsonable(fitted.warnings),
        "validation": validation,
        "part": "fitted on Train, threshold chosen on Validation",
    }
    m = fitted.model
    if isinstance(m, LinearModel):
        # Validation values outside a log transform are read as missing: say how many
        ood = log_out_of_domain(
            out_of_domain(m.transforms, Xva, spec["features"]), part="Validation"
        )
        if ood is not None:
            out["warnings"] = [*out["warnings"], jsonable(ood)]
        out |= {
            "formula": formula(m),
            "intercept": m.intercept,
            "threshold": jsonable(m.threshold),
            "terms": [
                {
                    "kind": t.kind,
                    "features": list(t.features),
                    "coef": t.coef,
                    "label": _term_name(t, m),
                }
                for t in m.terms
            ],
            "transforms": {f: t.to_json() for f, t in m.transforms.items()},
            "medians": jsonable(m.medians),
        }
    else:
        out |= {"rule": m.text(), "impute": jsonable(m.impute)}
    return out


def _model_spec(a: Active, model_id: str) -> dict[str, Any]:
    for m in a.state.config["models"]:
        if m["id"] == model_id:
            spec: dict[str, Any] = m
            return spec
    raise ApiError(
        404,
        "unknown_model",
        f"There is no model {model_id!r}.",
        "Fit a model first, or pick one from the comparison table.",
    )


class FitBody(BaseModel):
    family: str
    features: list[str]
    settings: dict[str, Any] = {}
    criterion: dict[str, Any] | None = None
    name: str | None = None
    revision: int


@router.post("/model/fit")
def fit(body: FitBody, request: Request) -> dict[str, Any]:
    ws = workspace(request)
    a = ws.require()
    ds = a.dataset()
    _split(a, ds)
    if body.family not in FAMILIES:
        raise ApiError(
            422,
            "unknown_family",
            f"Unknown model family {body.family!r}.",
            f"Choose one of: {', '.join(FAMILIES)}.",
        )
    if not body.features:
        raise ApiError(
            422,
            "no_features",
            "Choose at least one feature.",
            "Select the features the model may use.",
        )
    for f in body.features:
        feature_index(ds, f)
    check_limit(list(body.features))
    if len(set(body.features)) != len(body.features):
        raise ApiError(
            422,
            "duplicate_features",
            "A feature is listed more than once.",
            "List each feature once.",
        )
    if body.criterion and body.criterion.get("name") not in CRITERIA:
        raise ApiError(
            422,
            "unknown_criterion",
            "Unknown threshold criterion.",
            f"Choose one of: {', '.join(sorted(CRITERIA))}.",
        )
    models = a.state.config["models"]
    n = 1 + max((int(m["id"][1:]) for m in models), default=0)
    spec = {
        "id": f"m{n}",
        "name": body.name,
        "family": body.family,
        "features": list(body.features),
        "settings": jsonable(body.settings),
        "criterion": jsonable(body.criterion),
    }
    try:
        out = summary(a, ds, spec)
    except (ValueError, TypeError, KeyError) as e:
        raise ApiError(
            422,
            "fit_failed",
            f"The model could not be fitted: {e}.",
            "Change the settings or features and try again.",
        ) from e
    a.state.commit({"models": [*models, spec]}, revision=body.revision)
    ws.persist(a)
    out["revision"] = a.state.revision
    return out


def _baseline(a: Active, ds: Dataset, res: SplitResult) -> tuple[str, NDArray[np.float64]]:
    """Best single feature by Train direction-corrected AUC (N36), oriented, on Validation."""
    tr, va = res.mask(0), res.mask(1)
    best: tuple[float, str, str] | None = None
    for f in ds.features:
        j = ds.features.index(f)
        x, y = ds.X[tr, j], ds.y[tr]
        keep = ~np.isnan(x)
        if keep.sum() < 2 or len(np.unique(y[keep])) < 2 or len(np.unique(x[keep])) < 2:
            continue
        d = resolve_direction(x[keep], y[keep])
        if best is None or d.corrected_auc > best[0]:
            best = (d.corrected_auc, f, d.direction)
    if best is None:
        raise ApiError(
            409, "no_baseline", "No usable feature for a baseline.", "Check the feature mapping."
        )
    _, f, direction = best
    j = ds.features.index(f)
    med = float(np.nanmedian(ds.X[tr, j]))
    x = np.where(np.isnan(ds.X[va, j]), med, ds.X[va, j])
    return f, x if direction == "upper" else -x


@router.get("/models")
def list_models(request: Request) -> dict[str, Any]:
    return models_payload(workspace(request).require())


def models_payload(a: Active) -> dict[str, Any]:
    """Every fitted model's summary and, with a split, the Validation comparison."""
    ds = a.dataset()
    specs = a.state.config["models"]
    out: dict[str, Any] = {"models": [summary(a, ds, s) for s in specs]}
    res = a.split_result(ds)
    if res is None:
        out["comparison"] = None
        return out
    seed = a.state.config["seed"]
    target = a.state.config["target_fpr"] or 0.1
    key = {
        **a.data_key(),
        "split": res.config.to_json(),
        "models": specs,
        "seed": seed,
        "target": target,
    }

    def build() -> dict[str, Any]:
        name, base = _baseline(a, ds, res)
        va = res.mask(1)
        entries = [Entry(name, "baseline", scores=base)]
        for s in specs:
            fitted = _fit(a, ds, s)
            cols = [ds.features.index(f) for f in s["features"]]
            Xva = ds.X[va][:, cols]
            label = f"{s['id']} {s.get('name') or s['family']}"
            entries.append(
                Entry(label, "model", scores=fitted.scores_fn(Xva), n_features=len(s["features"]))
            )
        table = compare(entries, ds.y[va], target_fpr=target, seed=seed)
        return {
            "baseline": name,
            "rows": jsonable(table.rows),
            "roc": {
                name: {"fpr": pack(np.asarray(fpr)), "tpr": pack(np.asarray(tpr))}
                for name, (fpr, tpr) in table.roc.items()
            },
            "verdict": table.verdict,
            "part": "Validation",
            "target_fpr": target,
        }

    out["comparison"] = a.state.cached("comparison", key, build)
    return out


class EvaluateBody(BaseModel):
    config_name: str
    target: dict[str, str]
    revision: int


def _test_results(
    a: Active, ds: Dataset, target: dict[str, str]
) -> tuple[dict[str, Any], dict[str, Any]]:
    res = _split(a, ds)
    te = res.mask(2)
    yt = ds.y[te]
    if "model" in target:
        spec = _model_spec(a, target["model"])
        fitted = _fit(a, ds, spec)
        cols = [ds.features.index(f) for f in spec["features"]]
        Xt = ds.X[te][:, cols]
        pred = fitted.model.predict(Xt)
        extra: dict[str, Any] = {
            "auc": jsonable(auc(confusion_curve(fitted.scores_fn(Xt), yt, "upper")))
        }
        if isinstance(fitted.model, LinearModel):
            ood = out_of_domain(fitted.model.transforms, Xt, spec["features"])
            if ood:  # Test values outside a log transform are read as missing
                extra["out_of_domain"] = ood
                extra["warnings"] = ["log_out_of_domain"]
        config: dict[str, Any] = {"model": spec}
    elif "feature" in target:
        f = target["feature"]
        j = feature_index(ds, f)
        rule, config = feature_rule(a, f)
        pred = rule.predict(ds.X[te, j])
        extra = {}
    else:
        raise ApiError(
            422,
            "invalid_target",
            "Say what to evaluate.",
            "Send target {model: id} or {feature: name}.",
        )
    tp = int((pred & (yt == 1)).sum())
    fp = int((pred & (yt != 1)).sum())
    P, N = int((yt == 1).sum()), int((yt != 1).sum())
    results = {"target": dict(target), **counts_payload(tp, fp, P - tp, N - fp), **extra}
    return results, config


@router.post("/model/evaluate")
def evaluate(body: EvaluateBody, request: Request) -> dict[str, Any]:
    ws = workspace(request)
    a = ws.require()
    ds = a.dataset()
    name = body.config_name.strip()
    if not name:
        raise ApiError(
            422,
            "name_required",
            "A test evaluation needs a configuration name.",
            "Name this configuration so the test log can show what was evaluated.",
        )
    results, config = _test_results(a, ds, body.target)
    config = with_context(a, ds, config)
    previous = a.state.log["test_evaluations"]
    if previous:
        results["warnings"] = [*results.get("warnings", []), "test_reused"]
    entry = {
        "n": len(previous) + 1,
        "timestamp": dt.datetime.now(dt.UTC).isoformat(),
        "config_name": name,
        "config": config,
        "split_version": a.state.config["split"]["active_version"],
        "results": results,
    }
    a.state.append_log("test_evaluations", entry, revision=body.revision)
    ws.persist(a)
    count = len(previous) + 1
    return {
        "results": results,
        "evaluation_count": count,
        "warning": REPEAT_WARNING if count > 1 else None,
        "revision": a.state.revision,
    }


@router.get("/test-log")
def test_log(request: Request) -> dict[str, Any]:
    a = workspace(request).require()
    return {"entries": a.state.log["test_evaluations"]}


@router.get("/model/{model_id}/export", response_model=None)
def export(model_id: str, request: Request, format: str = "json") -> Any:
    a = workspace(request).require()
    ds = a.dataset()
    spec = _model_spec(a, model_id)
    fitted = _fit(a, ds, spec)
    info = summary(a, ds, spec)
    d = export_definition(
        fitted.model,
        features=list(spec["features"]),
        criterion=spec.get("criterion") or {"name": "youden", "params": {}},
        split_version=a.state.config["split"]["active_version"],
        seed=a.state.config["seed"],
        data_sha256=a.doc["dataset"]["sha256"],
        validation_metrics={c["key"]: c["value"] for c in info["validation"]["metrics"]},
    )
    if format == "python":
        return PlainTextResponse(generate(d))
    if format != "json":
        raise ApiError(
            422, "unknown_format", f"Unknown export format {format!r}.", "Use json or python."
        )
    return d


def feature_rule(a: Active, f: str) -> tuple[ThresholdRule | BandRule, dict[str, Any]]:
    """The feature's operating point (its committed band, else its threshold rule) and the
    configuration logged for it."""
    band = committed_band(a, f)
    if band is not None:
        mode, lo, hi = band["mode"], float(band["a"]), float(band["b"])
        rule = band_rule(a, f, mode, lo, hi)
        return rule, {
            "feature": f,
            "rule": rule.text(f),
            "band": {"mode": mode, "a": lo, "b": hi},
        }
    chosen = threshold_result(a, committed_threshold_body(a, f))
    t_rule = ThresholdRule(chosen["direction"], float(chosen["threshold"]))
    return t_rule, {"feature": f, "rule": chosen["rule"], "threshold": chosen["threshold"]}


@dataclass(frozen=True)
class Target:
    model: Any
    feature: str | None
    config: dict[str, Any]
    train_std: float
    name: str


def resolve_target(a: Active, ds: Dataset, target: str) -> Target:
    """``feature:<name>`` (its current threshold rule) or ``model:<id>``."""
    kind, _, ref = target.partition(":")
    res = a.split_result(ds)
    tr = res.mask(0) if res is not None else np.ones(len(ds.y), dtype=bool)
    if kind == "feature" and ref:
        j = feature_index(ds, ref)
        rule, config = feature_rule(a, ref)
        std = float(np.nanstd(ds.X[tr, j]))
        return Target(rule, ref, with_context(a, ds, config), std, ref)
    if kind == "model" and ref:
        spec = _model_spec(a, ref)
        fitted = _fit(a, ds, spec)
        cols = [ds.features.index(f) for f in spec["features"]]
        if isinstance(fitted.model, LinearModel):
            std = float(np.std(fitted.scores_fn(ds.X[tr][:, cols])))
        else:
            std = 1.0  # rule lists have no score; margins are NaN
        return Target(
            fitted.model,
            None,
            with_context(a, ds, {"model": spec}),
            std,
            spec.get("name") or ref,
        )
    raise ApiError(
        422, "invalid_target", f"Unknown target {target!r}.", "Use feature:<name> or model:<id>."
    )


def with_context(a: Active, ds: Dataset, config: dict[str, Any]) -> dict[str, Any]:
    """A logged configuration names what fixes the Test rows and the fit: the data
    (fingerprint of the prepared dataset), the split and the seed."""
    number = a.state.config["split"]["active_version"]
    context = {
        "data": ds.fingerprint,
        "split": None if number is None else a.split_config(number),
        "seed": a.state.config["seed"],
    }
    out: dict[str, Any] = jsonable({**config, "context": context})
    return out


# --- Feature selection (spec §8.3) ------------------------------------------------------


class SelectionBody(BaseModel):
    features: list[str] | None = None


def _selection_rows(
    a: Active, ds: Dataset, features: list[str] | None
) -> tuple[list[str], NDArray[np.bool_], NDArray[np.bool_]]:
    res = _split(a, ds)
    if features is None:
        excluded = {r["feature"] for r in _usable_rows(a, ds) if r["excluded"]}
        features = [f for f in ds.features if f not in excluded]
    for f in features:
        feature_index(ds, f)
    return list(features), res.mask(0), res.mask(1)


def _usable_rows(a: Active, ds: Dataset) -> list[dict[str, Any]]:
    from ecw.core.ranking import rank_features
    from ecw.core.validate import excluded_from_ranking

    train, _ = a.train_dataset(ds)
    out: list[dict[str, Any]] = rank_features(train, excluded=excluded_from_ranking(a.report()))
    return out


@router.post("/selection/l1")
def selection_l1(body: SelectionBody, request: Request) -> dict[str, Any]:
    a = workspace(request).require()
    ds = a.dataset()
    names, tr, va = _selection_rows(a, ds, body.features)
    cols = [ds.features.index(f) for f in names]
    seed = a.state.config["seed"]
    key = {**a.analysis_key(), "l1": names}

    def build() -> dict[str, Any]:
        pre = Preprocessor.fit(ds.X[tr][:, cols], names)
        path = l1_path(
            pre.transform(ds.X[tr][:, cols]),
            ds.y[tr],
            pre.transform(ds.X[va][:, cols]),
            ds.y[va],
            names,
            target_fpr=a.state.config["target_fpr"],
            seed=seed,
        )
        return {
            "features": names,
            "path": jsonable(path),
            "part": "fitted on Train, scored on Validation",
        }

    out: dict[str, Any] = a.state.cached("l1_path", key, build)
    return out


@router.post("/selection/stepwise")
def selection_stepwise(body: SelectionBody, request: Request) -> dict[str, Any]:
    a = workspace(request).require()
    ds = a.dataset()
    names, tr, va = _selection_rows(a, ds, body.features)
    cols = [ds.features.index(f) for f in names]
    key = {**a.analysis_key(), "stepwise": names}

    def build() -> dict[str, Any]:
        r = forward_stepwise(
            ds.X[tr][:, cols],
            ds.y[tr],
            ds.X[va][:, cols],
            ds.y[va],
            names,
            target_fpr=a.state.config["target_fpr"],
            seed=a.state.config["seed"],
        )
        return {"selected": r.selected, "stopped": r.stopped, "trace": jsonable(r.trace)}

    out: dict[str, Any] = a.state.cached("stepwise", key, build)
    return out


@router.get("/model/{model_id}/rounding")
def rounding(model_id: str, request: Request, digits: int = 3) -> dict[str, Any]:
    """Coefficients rounded to k significant digits and what that does on Validation."""
    a = workspace(request).require()
    ds = a.dataset()
    spec = _model_spec(a, model_id)
    fitted = _fit(a, ds, spec)
    if not isinstance(fitted.model, LinearModel):
        raise ApiError(
            422,
            "not_linear",
            "Only linear models have coefficients to round.",
            "Pick a logistic regression or LDA model.",
        )
    if not 1 <= digits <= 6:
        raise ApiError(
            422,
            "invalid_digits",
            "Round to 1–6 significant digits.",
            "Choose a number of digits from 1 to 6.",
        )
    va = _split(a, ds).mask(1)
    cols = [ds.features.index(f) for f in spec["features"]]
    r = round_model(fitted.model, ds.X[va][:, cols], ds.y[va], digits=digits)
    return {
        "digits": digits,
        "formula": formula(r.model),
        "threshold": jsonable(r.model.threshold),
        "changes": jsonable(r.changes),
        "threshold_crossed": r.threshold_crossed,
    }
