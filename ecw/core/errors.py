"""Error analysis (spec §9.3): the error table, per-event contributions, CSV export.

Margin is signed so that positive means "on the predicted-event side":
score − t for an upper threshold or a linear model, t − score for a lower threshold, and
for a band the distance to the nearest edge (positive inside an "inside" band). Rule
lists (AND/OR) have no score, so their margin is NaN and the near-miss tab is empty.
Near misses are rows with |margin| ≤ δ, δ = 0.25 Train-std of the score by default (N39).
"""

from __future__ import annotations

import csv
import io
import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from ecw.core.deploy import LinearModel
from ecw.core.parts import TestLocked
from ecw.core.rule_model import RuleModel
from ecw.core.rules import BandRule, ThresholdRule
from ecw.core.testlock import TestLock, _snapshot

COLUMNS = ["row_id", "label", "prediction", "score", "margin", "margin_train_std"]
DEFAULT_DELTA = 0.25  # Train-std units (N39)
TABS = ("fp", "fn", "near", "all")


@dataclass(frozen=True)
class ErrorTable:
    columns: list[str]
    tabs: dict[str, list[dict[str, Any]]]
    delta: float  # in score units
    part: str


def score_margin(
    model: Any, X: NDArray[np.float64], names: list[str], feature: str | None = None
) -> tuple[NDArray[np.float64], NDArray[np.bool_], NDArray[np.float64]]:
    """(score, prediction, signed margin) for every row."""
    X = np.asarray(X, dtype=np.float64)
    if isinstance(model, (ThresholdRule, BandRule)):
        if feature is None:
            raise ValueError("a single-feature rule needs the feature it applies to")
        x = X[:, names.index(feature)]
        pred = model.predict(x)
        with np.errstate(invalid="ignore"):
            if isinstance(model, ThresholdRule):
                d = x - model.threshold
                margin = d if model.direction == "upper" else -d
            else:
                inside = np.minimum(x - model.a, model.b - x)  # > 0 inside, < 0 outside
                margin = inside if model.mode == "inside" else -inside
        return x.copy(), pred, np.asarray(margin, dtype=np.float64) + 0.0  # no -0.0
    if isinstance(model, LinearModel):
        if not math.isfinite(model.threshold):
            raise ValueError("the model's threshold must be frozen on Validation first")
        cols = [names.index(f) for f in model.features]
        s = model.score(X[:, cols])
        return s, np.asarray(s >= model.threshold), s - model.threshold
    if isinstance(model, RuleModel):
        cols = [names.index(f) for f in model.features]
        nan = np.full(len(X), np.nan)
        return nan, model.predict(X[:, cols]), nan.copy()
    raise TypeError(f"unsupported model type {type(model).__name__}")


PARTS = ("train", "validation", "test", "all")


def check_part(
    part: str,
    lock: TestLock | None,
    config_name: str | None,
    *,
    config: dict[str, Any] | None = None,
    split_version: int | None = None,
) -> str:
    """Normalize ``part``. Test-part rows are shown only for the same configuration (name
    and contents) already evaluated on Test with the same split version."""
    key = part.strip().lower()
    if key not in PARTS:
        raise ValueError(f"unknown part {part!r}; choose one of {', '.join(PARTS)}")
    if key != "test":
        return key
    if lock is None or config_name is None or split_version is None:
        raise TestLocked()
    want = _snapshot(config or {})
    name = config_name.strip()
    if not any(
        e.config_name == name and e.config == want and e.split_version == split_version
        for e in lock.entries
    ):
        raise TestLocked()
    return key


def _py(v: Any) -> Any:
    if isinstance(v, np.bool_):
        return bool(v)
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.floating):
        return float(v)
    return v


def error_table(
    model: Any,
    X: NDArray[np.float64],
    y: NDArray[np.int8],
    row_ids: NDArray[np.int64],
    names: list[str],
    *,
    train_std: float,
    feature: str | None = None,
    delta: float = DEFAULT_DELTA,
    metadata: dict[str, list[Any]] | None = None,
    part: str = "validation",
    lock: TestLock | None = None,
    config_name: str | None = None,
    config: dict[str, Any] | None = None,
    split_version: int | None = None,
) -> ErrorTable:
    """Rows of one part with their score and margin; ``delta`` is in Train-std units."""
    part = check_part(part, lock, config_name, config=config, split_version=split_version)
    X = np.asarray(X, dtype=np.float64)
    y = np.asarray(y)
    if not (len(X) == len(y) == len(row_ids)):
        raise ValueError(
            f"X, y and row_ids must have the same rows ({len(X)}, {len(y)}, {len(row_ids)})"
        )
    if not (math.isfinite(train_std) and train_std > 0):
        raise ValueError("the Train standard deviation of the score must be positive")
    score, pred, margin = score_margin(model, X, names, feature)
    d = delta * train_std
    meta = metadata or {}
    for k, v in meta.items():
        if len(v) != len(y):
            raise ValueError(f"metadata column {k!r} has {len(v)} values for {len(y)} rows")
    columns = [*COLUMNS, *names, *meta]
    with np.errstate(invalid="ignore", divide="ignore"):
        in_std = margin / train_std
    rows = []
    for i in range(len(y)):
        r: dict[str, Any] = {
            "row_id": int(row_ids[i]),
            "label": int(y[i]),
            "prediction": bool(pred[i]),
            "score": float(score[i]),
            "margin": float(margin[i]),
            "margin_train_std": float(in_std[i]),
        }
        for j, n in enumerate(names):
            r[n] = float(X[i, j])
        for k, v in meta.items():
            r[k] = _py(v[i])
        rows.append(r)
    order = sorted(
        range(len(rows)),
        key=lambda i: (
            math.isnan(rows[i]["margin"]),
            -abs(rows[i]["margin"]) if not math.isnan(rows[i]["margin"]) else 0.0,
            rows[i]["row_id"],
        ),
    )
    ordered = [rows[i] for i in order]
    tabs = {
        "fp": [r for r in ordered if r["prediction"] and r["label"] == 0],
        "fn": [r for r in ordered if not r["prediction"] and r["label"] == 1],
        "near": [r for r in ordered if not math.isnan(r["margin"]) and abs(r["margin"]) <= d],
        "all": ordered,
    }
    return ErrorTable(columns, tabs, float(d), part)


def contribution_baseline(
    model: LinearModel, X_train: NDArray[np.float64], names: list[str]
) -> dict[str, float]:
    """Train mean of each feature after its transform and median imputation (N39)."""
    X = np.asarray(X_train, dtype=np.float64)
    out = {}
    for f in model.features:
        u = model.transforms[f].apply(X[:, names.index(f)])
        out[f] = float(np.mean(np.where(np.isnan(u), model.medians[f], u)))
    return out


def _label(kind: str, feats: tuple[str, ...]) -> str:
    if kind == "product":
        return f"{feats[0]}*{feats[1]}"
    if kind == "square":
        return f"{feats[0]}^2"
    if kind == "missing":
        return f"{feats[0]}__missing"
    return feats[0]


def contributions(
    model: Any, x: NDArray[np.float64], names: list[str], baseline: dict[str, float]
) -> list[dict[str, Any]] | None:
    """Per-term contributions w′·(term(u) − term(μ)) for one row of a linear model.

    The reference point holds every present feature at its Train mean (``baseline``) and
    every missing feature at its imputed value, so imputed values contribute 0 and are
    marked ``imputed``; missing-indicator terms likewise contribute 0. The bars sum to
    score(row) − score(reference). Non-linear models return None.
    """
    if not isinstance(model, LinearModel):
        return None
    x = np.asarray(x, dtype=np.float64)
    u: dict[str, float] = {}
    ref: dict[str, float] = {}
    missing: dict[str, bool] = {}
    for f in model.features:
        raw = float(model.transforms[f].apply(np.array([x[names.index(f)]]))[0])
        missing[f] = math.isnan(raw)
        u[f] = model.medians[f] if missing[f] else raw
        ref[f] = u[f] if missing[f] else baseline[f]
    out = []
    for t in model.terms:
        fs = t.features
        if t.kind == "linear":
            v = t.coef * (u[fs[0]] - ref[fs[0]])
        elif t.kind == "product":
            v = t.coef * (u[fs[0]] * u[fs[1]] - ref[fs[0]] * ref[fs[1]])
        elif t.kind == "square":
            v = t.coef * (u[fs[0]] ** 2 - ref[fs[0]] ** 2)
        else:  # missing indicator: the reference shares the row's own indicator
            v = 0.0
        imputed = all(missing[f] for f in fs)
        out.append({"term": _label(t.kind, fs), "value": float(v), "imputed": imputed})
    return out


_FORMULA_START = ("=", "+", "-", "@", "\t", "\r", "\n")
BOM = "\ufeff"


def _guard(text: str) -> str:
    # spreadsheet formula-injection guard for text cells and header names
    return "'" + text if text.startswith(_FORMULA_START) else text


def _cell(v: Any) -> str:
    if v is None or v is pd.NA or v is pd.NaT:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return "" if math.isnan(v) else repr(v)
    return _guard(str(v))


def error_csv(table: ErrorTable, tab: str) -> bytes:
    """One tab of the error table as CSV: header, one line per row, floats at full
    (``repr``) precision, missing values empty, UTF-8 with BOM so Excel reads it."""
    if tab not in table.tabs:
        raise ValueError(f"unknown tab {tab!r}; choose one of {', '.join(TABS)}")
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow([_guard(c) for c in table.columns])
    for r in table.tabs[tab]:
        w.writerow([_cell(r[c]) for c in table.columns])
    return (BOM + buf.getvalue()).encode("utf-8")
