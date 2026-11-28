"""Single-feature endpoints (spec §5): ROC/PR per feature and the feature ranking."""

from __future__ import annotations

import base64
from dataclasses import replace
from typing import Any, Literal

import numpy as np
from fastapi import APIRouter, Request
from numpy.typing import NDArray
from pydantic import BaseModel, Field

from ecw.api.deps import active, feature_index, part_rows, workspace
from ecw.api.errors import ApiError
from ecw.api.jsonable import jsonable
from ecw.api.workspace import Active
from ecw.core.ci import delong, metric_cis
from ecw.core.criteria import CRITERIA, ConfusionPoints, CriterionSpec, choose, snap, snap_band
from ecw.core.dataset import Dataset
from ecw.core.direction import resolve_direction
from ecw.core.format import operating_point_sentence
from ecw.core.metrics import adjust_for_prevalence, compute
from ecw.core.profile import distribution
from ecw.core.ranking import pairwise_delong, rank_features
from ecw.core.roc import Curve, auc, average_precision, confusion_curve, partial_auc, pr_curve
from ecw.core.rules import BandRule, ThresholdRule
from ecw.core.validate import excluded_from_ranking, pr_promoted
from ecw.core.warnings import accuracy_trap, in_sample, small_counts

router = APIRouter(prefix="/api")
PACK_ABOVE = 5000


def pack(a: NDArray[Any]) -> Any:
    """Plain list up to 5,000 values; above that a base64 little-endian array."""
    if a.size <= PACK_ABOVE:
        return jsonable(a)
    if np.issubdtype(a.dtype, np.integer):
        arr, dtype = a.astype("<i8"), "int64"
    else:
        arr, dtype = a.astype("<f8"), "float64"
    return {"dtype": dtype, "b64": base64.b64encode(arr.tobytes()).decode("ascii")}


class RocBody(BaseModel):
    feature: str
    part: str | None = None
    direction_mode: Literal["auto", "upper", "lower"] = "auto"
    form: Literal["threshold"] = "threshold"
    pauc_alpha: float | None = Field(default=None, gt=0.0, le=1.0)


@router.post("/roc")
def roc(body: RocBody, request: Request) -> dict[str, Any]:
    a = active(request)
    ds = a.dataset()
    j = feature_index(ds, body.feature)
    rows, label = part_rows(a, ds, body.part)
    alpha = body.pauc_alpha or a.state.config["target_fpr"] or 0.1
    key = {
        **a.analysis_key(),
        "feature": body.feature,
        "part": label,
        "direction": body.direction_mode,
        "alpha": alpha,
    }

    def build() -> dict[str, Any]:
        x, y = ds.X[rows, j], ds.y[rows]
        keep = ~np.isnan(x)
        x, y = x[keep], y[keep]
        d = resolve_direction(x, y, body.direction_mode)
        c = confusion_curve(x, y, d.direction)
        pr = pr_curve(c)
        p = partial_auc(c, alpha)
        return {
            "feature": body.feature,
            "part": label,
            "n": int(len(y)),
            "direction": d.direction,
            "auto": d.auto,
            "badge": d.badge,
            "auc": auc(c),
            "auc_label": d.corrected_auc_label,
            "auc_ci": jsonable(delong(x, y, d.direction).ci()),
            "pauc": {"raw": p.raw, "standardized": p.standardized, "alpha": p.alpha},
            "ap": average_precision(c),
            "roc": {"fpr": pack(c.fp / c.N), "tpr": pack(c.tp / c.P)},
            "pr": {"recall": pack(pr.recall), "precision": pack(pr.precision)},
            "grid": {
                "thresholds": pack(c.thresholds),
                "tp": pack(c.tp),
                "fp": pack(c.fp),
                "P": c.P,
                "N": c.N,
            },
            "pr_promoted": pr_promoted(c.P / (c.P + c.N)),
        }

    out: dict[str, Any] = a.state.cached("roc", key, build)
    return out


def ranking_rows(a: Active) -> tuple[Dataset, list[dict[str, Any]], str]:
    """Train rows once a split exists (else all data), the ranked rows and that label."""
    ds, label = a.train_dataset(a.dataset())
    excluded = excluded_from_ranking(a.report())
    target = a.state.config["target_fpr"]
    rows: list[dict[str, Any]] = a.state.cached(
        "ranking",
        {**a.analysis_key(), "target_fpr": target},
        lambda: rank_features(ds, excluded=excluded, target_fpr=target),
    )
    return ds, rows, label


@router.get("/ranking")
def ranking(request: Request, pairwise: int | None = None) -> dict[str, Any]:
    a = active(request)
    ds, rows, label = ranking_rows(a)
    out: dict[str, Any] = {"rows": jsonable(rows), "part": label}
    if pairwise:
        k = max(2, min(int(pairwise), 10))
        out["pairwise"] = a.state.cached(
            "pairwise",
            {**a.analysis_key(), "k": k},
            lambda: jsonable(pairwise_delong(ds, rows, k)),
        )
    return out


# --- Threshold (spec §5.3–5.4, §9.1) -------------------------------------------------


class ThresholdBody(BaseModel):
    feature: str
    criterion: str = "youden"
    params: dict[str, Any] = {}
    index: int | None = None
    value: float | None = None
    direction_mode: Literal["auto", "upper", "lower"] = "auto"
    commit: bool = False
    revision: int | None = None


def _curve(
    a: Active, ds: Dataset, j: int, rows: NDArray[np.bool_], label: str, feature: str, mode: str
) -> tuple[Curve, NDArray[np.float64], NDArray[np.int8], str]:
    key = {**a.analysis_key(), "feature": feature, "part": label, "direction": mode}

    def build() -> tuple[Curve, NDArray[np.float64], NDArray[np.int8], str]:
        x, y = ds.X[rows, j], ds.y[rows]
        keep = ~np.isnan(x)
        x, y = x[keep], y[keep]
        d = resolve_direction(x, y, mode)  # type: ignore[arg-type]
        return confusion_curve(x, y, d.direction), x, y, d.direction

    out: tuple[Curve, NDArray[np.float64], NDArray[np.int8], str] = a.state.cached(
        "curve", key, build
    )
    return out


def counts_payload(tp: int, fp: int, fn: int, tn: int) -> dict[str, Any]:
    P, N = tp + fn, fp + tn
    m = compute(tp, fp, fn, tn)
    cis = metric_cis(tp, fp, fn, tn)
    cards = [{"key": k, "value": jsonable(m[k]), "ci": jsonable(cis.get(k))} for k in CARD_KEYS]
    return {
        "confusion": {
            "counts": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
            "row_pct": jsonable(
                {
                    "tp": tp / P if P else float("nan"),
                    "fn": fn / P if P else float("nan"),
                    "fp": fp / N if N else float("nan"),
                    "tn": tn / N if N else float("nan"),
                }
            ),
        },
        "metrics": cards,
    }


CARD_KEYS = (
    "tpr",
    "fpr",
    "tnr",
    "fnr",
    "precision",
    "npv",
    "accuracy",
    "balanced_accuracy",
    "f1",
    "mcc",
    "youden_j",
    "prevalence",
)


def threshold_result(a: Active, body: ThresholdBody) -> dict[str, Any]:
    ds = a.dataset()
    j = feature_index(ds, body.feature)
    rows, label = part_rows(a, ds, None)
    c, x, y, direction = _curve(a, ds, j, rows, label, body.feature, body.direction_mode)
    pts = ConfusionPoints.from_curve(c)
    nearest_idx: int | None = None
    feasible, message = True, None
    if body.criterion == "manual":
        if body.index is not None:
            i = int(np.clip(body.index, 0, len(c.thresholds) - 1))
        elif body.value is not None:
            i = snap(c, body.value)
        else:
            raise ApiError(
                422,
                "invalid_request",
                "A manual threshold needs an index or value.",
                "Send index (grid position) or value (threshold).",
            )
        value = float("nan")
    else:
        if body.criterion not in CRITERIA:
            raise ApiError(
                422,
                "unknown_criterion",
                f"Unknown criterion {body.criterion!r}.",
                f"Choose one of: {', '.join(sorted(CRITERIA))}.",
            )
        try:
            ch = choose(pts, CriterionSpec(body.criterion, dict(body.params)))
        except (KeyError, TypeError, ValueError) as e:
            raise ApiError(
                422,
                "invalid_params",
                f"Invalid criterion parameters: {e}.",
                "Check the criterion's parameters.",
            ) from e
        i, value, feasible, message, nearest_idx = (
            ch.index,
            ch.value,
            ch.feasible,
            ch.message,
            ch.nearest_achievable,
        )
    t = float(c.thresholds[i])
    tp, fp = int(c.tp[i]), int(c.fp[i])
    fn, tn = c.P - tp, c.N - fp
    rule = ThresholdRule.from_data(direction, t, x)  # type: ignore[arg-type]
    out: dict[str, Any] = {
        "feature": body.feature,
        "part": label,
        "direction": direction,
        "criterion": body.criterion,
        "params": jsonable(body.params),
        "index": i,
        "grid_size": len(c.thresholds),
        "threshold": jsonable(t),
        "value": jsonable(value),
        "rule": rule.text(body.feature),
        "feasible": feasible,
        "message": message,
        "nearest_achievable": None,
        "sentence": operating_point_sentence(tp / c.P, fp / c.N),
        **counts_payload(tp, fp, fn, tn),
        "revision": a.state.revision,
    }
    if nearest_idx is not None:
        out["nearest_achievable"] = {
            "index": nearest_idx,
            "threshold": jsonable(float(c.thresholds[nearest_idx])),
            "tpr": float(c.tp[nearest_idx] / c.P),
            "fpr": float(c.fp[nearest_idx] / c.N),
        }
    parts = {label: out["metrics"]}
    split = a.split_result(ds)
    if split is not None:
        vm = split.mask(1)
        xv, yv = ds.X[vm, j], ds.y[vm]
        pred = rule.predict(xv)
        vtp = int((pred & (yv == 1)).sum())
        vfp = int((pred & (yv != 1)).sum())
        vP, vN = int((yv == 1).sum()), int((yv != 1).sum())
        parts["Validation"] = counts_payload(vtp, vfp, vP - vtp, vN - vfp)["metrics"]
    out["parts"] = parts
    warns = []
    if split is None:
        warns.append(in_sample())
    tpr_ci = metric_cis(tp, fp, fn, tn)["tpr"]
    sc = small_counts(n_pos=c.P, n_neg=c.N, tpr_ci=tpr_ci)
    if sc is not None:
        warns.append(sc)
    trap = accuracy_trap(c.P / (c.P + c.N))
    if trap is not None:
        warns.append(trap)
    out["warnings"] = jsonable(warns)
    out["form"] = "threshold"
    out["point"] = f"threshold:{direction}:{t!r}"
    out["deployment"] = deployment(a, tp, fp, fn, tn)
    return out


@router.post("/threshold")
def threshold(body: ThresholdBody, request: Request) -> dict[str, Any]:
    ws = workspace(request)
    a = ws.require()
    out = threshold_result(a, body)
    if body.commit:
        if body.revision is None:
            raise ApiError(
                422,
                "invalid_request",
                "Committing a threshold needs the revision.",
                "Send the session revision you last saw.",
            )
        features = a.state.config["features"]
        features[body.feature] = {
            "criterion": body.criterion,
            "params": jsonable(body.params),
            "index": out["index"],
            "direction_mode": body.direction_mode,
        }
        a.state.commit({"features": features}, revision=body.revision)
        ws.persist(a)
        out["revision"] = a.state.revision
    return out


def committed_threshold_body(a: Active, feature: str) -> ThresholdBody:
    """The feature's committed threshold, or the default criterion when only a band (or
    nothing) was committed."""
    saved = a.state.config["features"].get(feature)
    if saved is None or "criterion" not in saved:
        return ThresholdBody(feature=feature)
    if saved["criterion"] == "manual":
        return ThresholdBody(
            feature=feature,
            criterion="manual",
            index=saved["index"],
            direction_mode=saved["direction_mode"],
        )
    return ThresholdBody(
        feature=feature,
        criterion=saved["criterion"],
        params=saved["params"],
        direction_mode=saved["direction_mode"],
    )


def committed_band(a: Active, feature: str) -> dict[str, Any] | None:
    """The committed band, which is the feature's operating point when present (a threshold
    commit replaces the whole entry, so a stored band is always the newer choice)."""
    saved = a.state.config["features"].get(feature) or {}
    band: dict[str, Any] | None = saved.get("band")
    return band


@router.get("/threshold")
def current_threshold(feature: str, request: Request) -> dict[str, Any]:
    a = active(request)
    return threshold_result(a, committed_threshold_body(a, feature))


def operating_point(a: Active, feature: str) -> dict[str, Any]:
    """The feature's operating point: its committed band, else its threshold."""
    band = committed_band(a, feature)
    if band is not None:
        return band_result(a, feature, band["mode"], float(band["a"]), float(band["b"]))
    return threshold_result(a, committed_threshold_body(a, feature))


@router.get("/operating-point")
def current_operating_point(feature: str, request: Request) -> dict[str, Any]:
    a = active(request)
    feature_index(a.dataset(), feature)
    return operating_point(a, feature)


def deployment(a: Active, tp: int, fp: int, fn: int, tn: int) -> dict[str, Any] | None:
    """Precision and NPV at the expected deployment prevalence, when one is set."""
    pi = a.state.config["deployment_prevalence"]
    if pi is None:
        return None
    adj = adjust_for_prevalence(tp=tp, fp=fp, fn=fn, tn=tn, prevalence=float(pi))
    out: dict[str, Any] = jsonable(
        {
            "prevalence": pi,
            "precision": adj["deployment"]["precision"],
            "npv": adj["deployment"]["npv"],
            "precision_data": adj["in_data"]["precision"],
            "npv_data": adj["in_data"]["npv"],
        }
    )
    return out


# --- Distribution on the part in use (spec §5.4) ---------------------------------------


class DistributionBody(BaseModel):
    feature: str
    part: str | None = None


@router.post("/distribution")
def part_distribution(body: DistributionBody, request: Request) -> dict[str, Any]:
    a = active(request)
    ds = a.dataset()
    feature_index(ds, body.feature)
    rows, label = part_rows(a, ds, body.part)
    key = {**a.analysis_key(), "feature": body.feature, "part": label}

    def build() -> dict[str, Any]:
        sub = replace(ds, X=ds.X[rows], y=ds.y[rows], row_ids=ds.row_ids[rows])
        out: dict[str, Any] = jsonable(distribution(sub, body.feature))
        out["part"] = label
        return out

    result: dict[str, Any] = a.state.cached("part_distribution", key, build)
    return result


# --- Band form (spec §5.3) --------------------------------------------------------------


class BandBody(BaseModel):
    feature: str
    mode: Literal["inside", "outside"] = "inside"
    a: float
    b: float
    commit: bool = False
    revision: int | None = None


def band_rule(a: Active, feature: str, mode: str, lo: float, hi: float) -> BandRule:
    """The band rule, with edge neighbours from the analysis part (for printing)."""
    ds = a.dataset()
    j = feature_index(ds, feature)
    rows, _ = part_rows(a, ds, None)
    x = ds.X[rows, j]
    return BandRule.from_data(mode, lo, hi, x[~np.isnan(x)])  # type: ignore[arg-type]


def band_result(a: Active, feature: str, mode: str, lo: float, hi: float) -> dict[str, Any]:
    """Counts, metrics and warnings of a band on the analysis part, plus its Validation
    metrics once a split is confirmed (spec §5.1: bands are confirmed on validation data)."""
    ds = a.dataset()
    j = feature_index(ds, feature)
    rows, label = part_rows(a, ds, None)
    x, y = ds.X[rows, j], ds.y[rows]
    keep = ~np.isnan(x)
    x, y = x[keep], y[keep]
    rule = band_rule(a, feature, mode, lo, hi)
    pred = rule.predict(x)
    tp = int((pred & (y == 1)).sum())
    fp = int((pred & (y != 1)).sum())
    P, N = int((y == 1).sum()), int((y != 1).sum())
    fn, tn = P - tp, N - fp
    out: dict[str, Any] = {
        "feature": feature,
        "form": "band",
        "criterion": "band",
        "mode": mode,
        "part": label,
        "a": lo,
        "b": hi,
        "threshold": None,
        "rule": rule.text(feature),
        "point": f"band:{mode}:{lo!r}:{hi!r}",
        "sentence": operating_point_sentence(
            tp / P if P else float("nan"), fp / N if N else float("nan")
        ),
        **counts_payload(tp, fp, fn, tn),
        "deployment": deployment(a, tp, fp, fn, tn),
        "note": BAND_NOTE,
        "revision": a.state.revision,
    }
    parts = {label: out["metrics"]}
    split = a.split_result(ds)
    if split is not None:
        vm = split.mask(1)
        xv, yv = ds.X[vm, j], ds.y[vm]
        vpred = rule.predict(xv)
        vtp = int((vpred & (yv == 1)).sum())
        vfp = int((vpred & (yv != 1)).sum())
        vP, vN = int((yv == 1).sum()), int((yv != 1).sum())
        parts["Validation"] = counts_payload(vtp, vfp, vP - vtp, vN - vfp)["metrics"]
    out["parts"] = parts
    warns = [] if split is not None else [in_sample()]
    sc = small_counts(n_pos=P, n_neg=N, tpr_ci=metric_cis(tp, fp, fn, tn)["tpr"])
    if sc is not None:
        warns.append(sc)
    trap = accuracy_trap(P / (P + N)) if P + N else None
    if trap is not None:
        warns.append(trap)
    out["warnings"] = jsonable(warns)
    return out


@router.post("/band")
def band(body: BandBody, request: Request) -> dict[str, Any]:
    ws = workspace(request)
    a = ws.require()
    ds = a.dataset()
    j = feature_index(ds, body.feature)
    rows, _ = part_rows(a, ds, None)
    x = ds.X[rows, j]
    x = x[~np.isnan(x)]
    if not (np.isfinite(body.a) and np.isfinite(body.b)):
        raise ApiError(422, "invalid_band", "Band edges must be numbers.", "Drag both edges.")
    lo, hi = snap_band(x, body.a, body.b)
    out = band_result(a, body.feature, body.mode, lo, hi)
    if body.commit:
        if body.revision is None:
            raise ApiError(
                422,
                "invalid_request",
                "Committing a band needs the revision.",
                "Send the session revision you last saw.",
            )
        features = a.state.config["features"]
        entry = dict(features.get(body.feature) or {})
        entry["band"] = {"mode": body.mode, "a": lo, "b": hi}
        features[body.feature] = entry
        a.state.commit({"features": features}, revision=body.revision)
        ws.persist(a)
        out["revision"] = a.state.revision
    return out


class ClearBandBody(BaseModel):
    feature: str
    revision: int


@router.post("/band/clear")
def clear_band(body: ClearBandBody, request: Request) -> dict[str, Any]:
    """Drop the committed band, so the feature's threshold is its operating point again
    (an undoable commit)."""
    ws = workspace(request)
    a = ws.require()
    feature_index(a.dataset(), body.feature)
    features = a.state.config["features"]
    entry = dict(features.get(body.feature) or {})
    if "band" not in entry:
        raise ApiError(
            409, "no_band", f"No band is committed for {body.feature}.", "Nothing to clear."
        )
    del entry["band"]
    if entry:
        features[body.feature] = entry
    else:
        del features[body.feature]
    a.state.commit({"features": features}, revision=body.revision)
    ws.persist(a)
    out = operating_point(a, body.feature)
    out["revision"] = a.state.revision
    return out


BAND_NOTE = (
    "A band has two parameters and overfits more easily than a single threshold. "
    "Confirm it on validation data."
)
