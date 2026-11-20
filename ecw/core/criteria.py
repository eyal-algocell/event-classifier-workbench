"""Threshold criteria (spec §5.3).

A criterion scores a set of operating points (a ROC curve, a band Pareto front, or any
confusion counts such as a rule-search grid, N14) and picks one. Each criterion is one
registered function returning (natural score, feasible mask); :func:`choose` applies the
spec's rules:

- the best score among feasible points wins;
- ties break by lower FPR, then higher TPR, then the more conservative point (the one
  that calls fewer events positive, i.e. earlier in strictest-first order) (N13);
- a constraint that only trivial points meet (nothing positive, or everything positive)
  is *unmet*: the trivial point is applied, ``feasible`` is False, and the nearest
  achievable point is returned separately, never applied silently (N12, E13).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ecw.core.band import BandFront, band_candidates
from ecw.core.format import format_rate
from ecw.core.metrics import compute
from ecw.core.roc import Curve

_EPS = 1e-12


@dataclass(frozen=True)
class ConfusionPoints:
    tp: NDArray[np.int64]
    fp: NDArray[np.int64]
    P: int
    N: int
    thresholds: NDArray[np.float64] | None = None  # for curves
    edges: tuple[NDArray[np.float64], NDArray[np.float64]] | None = None  # for bands

    @classmethod
    def from_curve(cls, curve: Curve) -> ConfusionPoints:
        return cls(curve.tp, curve.fp, curve.P, curve.N, thresholds=curve.thresholds)

    @classmethod
    def from_band(cls, front: BandFront) -> ConfusionPoints:
        return cls(front.tp, front.fp, front.P, front.N, edges=(front.a, front.b))

    @classmethod
    def from_arrays(
        cls, tp: NDArray[np.int64], fp: NDArray[np.int64], P: int, N: int
    ) -> ConfusionPoints:
        return cls(np.asarray(tp, dtype=np.int64), np.asarray(fp, dtype=np.int64), P, N)

    @property
    def tpr(self) -> NDArray[np.float64]:
        return self.tp / self.P

    @property
    def fpr(self) -> NDArray[np.float64]:
        return self.fp / self.N

    @property
    def nontrivial(self) -> NDArray[np.bool_]:
        nothing = (self.tp == 0) & (self.fp == 0)
        everything = (self.tp == self.P) & (self.fp == self.N)
        return np.asarray(~nothing & ~everything, dtype=bool)


@dataclass(frozen=True)
class CriterionSpec:
    name: str
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Choice:
    index: int
    value: float
    feasible: bool
    nearest_achievable: int | None
    criterion: str
    params: dict[str, Any]
    message: str | None = None


ScoreFn = Callable[[ConfusionPoints, dict[str, Any]], tuple[NDArray[np.float64], NDArray[np.bool_]]]


@dataclass(frozen=True)
class Criterion:
    name: str
    fn: ScoreFn
    maximize: bool
    constraint: str | None = None  # name of a constrained criterion's parameter


CRITERIA: dict[str, Criterion] = {}


def register(
    name: str, *, maximize: bool, constraint: str | None = None
) -> Callable[[ScoreFn], ScoreFn]:
    """Register a criterion: one function (points, params) -> (score, feasible mask)."""

    def deco(fn: ScoreFn) -> ScoreFn:
        CRITERIA[name] = Criterion(name, fn, maximize, constraint)
        return fn

    return deco


def _all(p: ConfusionPoints) -> NDArray[np.bool_]:
    return np.ones(len(p.tp), dtype=bool)


def _metric(p: ConfusionPoints, key: str, beta: float = 1.0) -> NDArray[np.float64]:
    m = compute(p.tp, p.fp, p.P - p.tp, p.N - p.fp, beta=beta)
    return np.asarray(m[key], dtype=np.float64)


@register("youden", maximize=True)
def _youden(
    p: ConfusionPoints, params: dict[str, Any]
) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
    return p.tpr - p.fpr, _all(p)


@register("closest_01", maximize=False)
def _closest(
    p: ConfusionPoints, params: dict[str, Any]
) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
    return np.sqrt(p.fpr**2 + (1.0 - p.tpr) ** 2), _all(p)


@register("max_balanced_accuracy", maximize=True)
def _balanced(
    p: ConfusionPoints, params: dict[str, Any]
) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
    return (p.tpr + 1.0 - p.fpr) / 2.0, _all(p)


@register("target_fpr", maximize=True, constraint="alpha")
def _target_fpr(
    p: ConfusionPoints, params: dict[str, Any]
) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
    return p.tpr, p.fpr <= float(params["alpha"]) + _EPS


@register("target_tpr", maximize=False, constraint="beta")
def _target_tpr(
    p: ConfusionPoints, params: dict[str, Any]
) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
    return p.fpr, p.tpr >= float(params["beta"]) - _EPS


def precision_at(p: ConfusionPoints, prevalence: float | None) -> NDArray[np.float64]:
    """Precision per point, in the data or recomputed at a deployment prevalence."""
    with np.errstate(divide="ignore", invalid="ignore"):
        if prevalence is None:
            called = p.tp + p.fp
            return np.where(called > 0, p.tp / np.maximum(called, 1), np.nan)
        num = prevalence * p.tpr
        den = num + (1.0 - prevalence) * p.fpr
        return np.where(den > 0, num / np.where(den > 0, den, 1.0), np.nan)


@register("target_precision", maximize=True, constraint="p")
def _target_precision(
    p: ConfusionPoints, params: dict[str, Any]
) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
    prec = precision_at(p, params.get("prevalence"))
    ok = np.nan_to_num(prec, nan=-1.0) >= float(params["p"]) - _EPS
    return p.tpr, ok


@register("max_fbeta", maximize=True)
def _fbeta(
    p: ConfusionPoints, params: dict[str, Any]
) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
    f = _metric(p, "fbeta", float(params.get("beta", 1.0)))
    return f, ~np.isnan(f)


@register("max_mcc", maximize=True)
def _mcc(
    p: ConfusionPoints, params: dict[str, Any]
) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
    m = _metric(p, "mcc")
    return m, ~np.isnan(m)


@register("min_cost", maximize=False)
def _cost(
    p: ConfusionPoints, params: dict[str, Any]
) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
    c_fp, c_fn = float(params["c_fp"]), float(params["c_fn"])
    if c_fp <= 0 or c_fn <= 0:
        raise ValueError("both costs must be positive")
    pi = params.get("prevalence")
    if pi is None:
        return c_fp * p.fp + c_fn * (p.P - p.tp), _all(p)
    return c_fp * (1.0 - pi) * p.fpr + c_fn * pi * (1.0 - p.tpr), _all(p)


@register("eer", maximize=False)
def _eer(
    p: ConfusionPoints, params: dict[str, Any]
) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
    return np.abs(p.fpr - (1.0 - p.tpr)), _all(p)


@register("manual", maximize=True)
def _manual(
    p: ConfusionPoints, params: dict[str, Any]
) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
    index = int(params["index"])
    if not 0 <= index < len(p.tp):
        raise ValueError(f"manual index {index} is outside 0..{len(p.tp) - 1}")
    score = np.zeros(len(p.tp))
    score[index] = 1.0
    return score, score > 0


def _best(
    p: ConfusionPoints, score: NDArray[np.float64], mask: NDArray[np.bool_], maximize: bool
) -> int:
    idx = np.flatnonzero(mask)
    s = score[idx] if maximize else -score[idx]
    top = s.max()
    tied = idx[s >= top - _EPS * max(1.0, abs(top))]
    order = np.lexsort((tied, -p.tp[tied], p.fp[tied]))  # lower FPR, higher TPR, earlier
    return int(tied[order[0]])


def _unmet_message(
    name: str, params: dict[str, Any], p: ConfusionPoints, nearest: int | None
) -> str:
    near = ""
    if name == "target_fpr":
        target, unit = f"FPR ≤ {format_rate(params['alpha'], 'guided')}", p.fpr
    elif name == "target_tpr":
        target, unit = f"TPR ≥ {format_rate(params['beta'], 'guided')}", p.tpr
    else:
        target = f"precision ≥ {format_rate(params['p'], 'guided')}"
        unit = precision_at(p, params.get("prevalence"))
    if nearest is not None:
        near = f" The nearest achievable is {format_rate(float(unit[nearest]), 'guided')}."
    return f"No threshold reaches {target}.{near}"


_UNDEFINED_NAMES = {"max_mcc": "MCC", "max_fbeta": "Fβ"}


def _useful(points: ConfusionPoints, name: str, feasible: NDArray[np.bool_]) -> NDArray[np.bool_]:
    """Points that meet a constraint in a non-trivial way (N12): a false-alarm or precision
    target must still catch a true event; a catch-rate target must still reject a false one."""
    if name == "target_tpr":
        return np.asarray(feasible & (points.fp < points.N), dtype=bool)
    return np.asarray(feasible & (points.tp > 0), dtype=bool)


def choose(points: ConfusionPoints, spec: CriterionSpec) -> Choice:
    if spec.name not in CRITERIA:
        raise ValueError(f"unknown criterion {spec.name!r}; valid: {', '.join(sorted(CRITERIA))}")
    crit = CRITERIA[spec.name]
    score, feasible = crit.fn(points, dict(spec.params))
    defined = feasible & ~np.isnan(score)
    if crit.constraint is None:
        if not defined.any():  # e.g. MCC on a constant feature: no threshold has a value
            label = _UNDEFINED_NAMES.get(spec.name, spec.name)
            return Choice(
                0,
                float("nan"),
                False,
                None,
                spec.name,
                dict(spec.params),
                f"{label} is not defined for any threshold here.",
            )
        i = _best(points, score, defined, crit.maximize)
        return Choice(i, float(score[i]), True, None, spec.name, dict(spec.params))
    useful = _useful(points, spec.name, defined)
    if useful.any():
        i = _best(points, score, useful, crit.maximize)
        return Choice(i, float(score[i]), True, None, spec.name, dict(spec.params))
    # Constraint met only by trivial points (or none): apply the trivial point, report nearest.
    trivial_everything = spec.name == "target_tpr"
    trivial = (
        (points.tp == points.P) & (points.fp == points.N)
        if trivial_everything
        else ((points.tp == 0) & (points.fp == 0))
    )
    applied = int(np.flatnonzero(trivial)[0]) if trivial.any() else 0
    nearest: int | None = None
    candidates = _useful(points, spec.name, np.ones(len(points.tp), dtype=bool))
    if candidates.any():
        if spec.name == "target_fpr":
            gap = points.fpr - float(spec.params["alpha"])
        elif spec.name == "target_tpr":
            gap = float(spec.params["beta"]) - points.tpr
        else:
            gap = float(spec.params["p"]) - np.nan_to_num(
                precision_at(points, spec.params.get("prevalence")), nan=-np.inf
            )
        nearest = _best(points, -gap, candidates, maximize=True)
    message = _unmet_message(spec.name, dict(spec.params), points, nearest)
    return Choice(
        applied, float(score[applied]), False, nearest, spec.name, dict(spec.params), message
    )


# --- Manual threshold: snapping and stepping (spec §5.4) ---------------------------------


def snap(curve: Curve, value: float) -> int:
    """Index of the grid threshold nearest to ``value`` (beyond the data: the ends)."""
    t = curve.thresholds
    # Beyond the data, the rule calls nothing or everything positive.
    if value > curve.x_max:
        return int(np.argmax(t))
    if value < curve.x_min:
        return int(np.argmin(t))
    candidates = np.flatnonzero(np.isfinite(t))
    if candidates.size == 0:  # a single unique value
        return int(np.argmax(t)) if value >= curve.x_max else int(np.argmin(t))
    return int(candidates[np.argmin(np.abs(t[candidates] - value))])


def step(curve: Curve, index: int, k: int) -> int:
    """Move ``k`` grid steps along the curve (arrow keys: ±1, Shift+arrow: ±10), clamped."""
    return int(np.clip(index + k, 0, len(curve.thresholds) - 1))


def snap_band(x: NDArray[np.float64], a: float, b: float) -> tuple[float, float]:
    """Snap each manual band edge to the nearest candidate edge; keep a <= b."""
    edges = band_candidates(np.asarray(x, dtype=np.float64))
    finite = edges[np.isfinite(edges)]

    def near(v: float) -> float:
        return float(finite[np.argmin(np.abs(finite - v))]) if finite.size else v

    lo, hi = sorted((near(a), near(b)))
    return lo, hi
