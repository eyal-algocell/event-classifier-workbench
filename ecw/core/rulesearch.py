"""Two-feature rule search (spec §8.1, §8.4).

For every feature pair, every direction pair (≥ / <) and AND / OR, on a 50-quantile grid
of Train thresholds per feature, counts come from one 2-D class table per pair and its
cumulative sums. Candidates are ranked by the active criterion (a manual threshold has
no meaning here, so it falls back to Youden, N14); the top 20 are re-scored on
Validation. A missing value never satisfies a condition.
"""

from __future__ import annotations

import itertools
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ecw.core.criteria import CRITERIA, ConfusionPoints, CriterionSpec
from ecw.core.exceptions import EcwError
from ecw.core.metrics import compute
from ecw.core.rule_model import Condition, RuleModel

GRID_SIZE = 50
TOP_K = 20
OPS = (">=", "<")


class Cancelled(EcwError):
    code = "cancelled"
    action = "Start the search again when needed."
    status = 409


def quantile_grid(x: NDArray[np.float64], size: int = GRID_SIZE) -> NDArray[np.float64]:
    v = x[~np.isnan(x)]
    if v.size == 0:
        return np.array([])
    q = np.quantile(v, (np.arange(size) + 1) / (size + 1))
    return np.unique(q)


@dataclass(frozen=True)
class Candidate:
    rule: RuleModel
    score: float
    train: dict[str, float]
    validation: dict[str, float] | None


@dataclass(frozen=True)
class SearchResult:
    candidates: list[Candidate]
    criterion: str
    pairs_evaluated: int
    all_counts: dict[tuple[Any, ...], tuple[int, int]] = field(default_factory=dict)


def _bins(x: NDArray[np.float64], grid: NDArray[np.float64]) -> NDArray[np.int64]:
    """0..len(grid): number of grid values <= x; NaN gets its own bin len(grid)+1."""
    b = np.searchsorted(grid, x, side="right").astype(np.int64)
    return np.where(np.isnan(x), len(grid) + 1, b)


def _pair_counts(
    bi: NDArray[np.int64], bj: NDArray[np.int64], ni: int, nj: int, flag: NDArray[np.bool_]
) -> dict[tuple[str, str, str], NDArray[np.int64]]:
    """Counts of flagged rows for every (op_i, op_j, AND/OR) and threshold pair."""
    T = np.zeros((ni + 2, nj + 2), dtype=np.int64)
    np.add.at(T, (bi[flag], bj[flag]), 1)
    V = T[: ni + 1, : nj + 1]  # rows with both values present
    # S[a, b] = rows with bin_i >= a and bin_j >= b (present values only)
    S = np.cumsum(np.cumsum(V[::-1, ::-1], axis=0), axis=1)[::-1, ::-1]
    S = np.pad(S, ((0, 1), (0, 1)))
    ge_i = np.cumsum(T[: ni + 1, :].sum(axis=1)[::-1])[::-1]  # bin_i >= a, j anything
    ge_j = np.cumsum(T[:, : nj + 1].sum(axis=0)[::-1])[::-1]
    pres_i = T[: ni + 1, :].sum()
    pres_j = T[:, : nj + 1].sum()
    both_i = V.sum(axis=1)
    both_j = V.sum(axis=0)
    a = np.arange(1, ni + 1)[:, None]  # x_i >= grid[a-1]  <=> bin_i >= a
    b = np.arange(1, nj + 1)[None, :]
    A_ge = ge_i[a]  # |x_i >= t|
    A_lt = pres_i - A_ge
    B_ge = ge_j[b]
    B_lt = pres_j - B_ge
    both_ge_i = np.cumsum(both_i[::-1])[::-1]
    both_ge_j = np.cumsum(both_j[::-1])[::-1]
    nboth = V.sum()
    gg = S[a, b]
    gl = both_ge_i[a] - gg  # i >= , j <
    lg = both_ge_j[b] - gg  # i < , j >=
    ll = nboth - gg - gl - lg
    out: dict[tuple[str, str, str], NDArray[np.int64]] = {}
    sizes = {
        (">=", ">="): (A_ge, B_ge, gg),
        (">=", "<"): (A_ge, B_lt, gl),
        ("<", ">="): (A_lt, B_ge, lg),
        ("<", "<"): (A_lt, B_lt, ll),
    }
    for (oi, oj), (ca, cb, cab) in sizes.items():
        out[(oi, oj, "AND")] = np.broadcast_to(cab, (ni, nj)).copy()
        out[(oi, oj, "OR")] = np.broadcast_to(ca + cb - cab, (ni, nj)).copy()
    return out


def _metrics(tp: int, fp: int, P: int, N: int) -> dict[str, float]:
    m = compute(tp, fp, P - tp, N - fp)
    return {
        "tp": tp,
        "fp": fp,
        "tpr": float(m["tpr"]),
        "fpr": float(m["fpr"]),
        "precision": float(m["precision"]),
        "youden_j": float(m["youden_j"]),
    }


def search_pairs(
    X: NDArray[np.float64],
    y: NDArray[np.int8],
    X_val: NDArray[np.float64] | None,
    y_val: NDArray[np.int8] | None,
    names: list[str],
    spec: CriterionSpec,
    *,
    pairs: list[tuple[str, str]] | None = None,
    grid_size: int = GRID_SIZE,
    top_k: int = TOP_K,
    progress: Callable[[float], None] | None = None,
    cancel: threading.Event | None = None,
    keep_all: bool = False,
) -> SearchResult:
    if spec.name == "manual":
        spec = CriterionSpec("youden")
    crit = CRITERIA[spec.name]
    X = np.asarray(X, dtype=np.float64)
    y = np.asarray(y)
    P, N = int((y == 1).sum()), int((y != 1).sum())
    index = {f: j for j, f in enumerate(names)}
    pair_list = pairs or list(itertools.combinations(names, 2))
    grids = {f: quantile_grid(X[:, index[f]], grid_size) for f in {f for p in pair_list for f in p}}
    pool: list[tuple[float, int, int, Any]] = []  # (score, -fp, tp, key)
    all_counts: dict[tuple[Any, ...], tuple[int, int]] = {}
    for done, (fi, fj) in enumerate(pair_list):
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        gi, gj = grids[fi], grids[fj]
        if len(gi) == 0 or len(gj) == 0:
            continue
        bi, bj = _bins(X[:, index[fi]], gi), _bins(X[:, index[fj]], gj)
        pos = _pair_counts(bi, bj, len(gi), len(gj), y == 1)
        neg = _pair_counts(bi, bj, len(gi), len(gj), y != 1)
        for key in pos:
            tp, fp = pos[key].ravel(), neg[key].ravel()
            pts = ConfusionPoints.from_arrays(tp, fp, P, N)
            score, feasible = crit.fn(pts, dict(spec.params))
            score = np.where(
                feasible & ~np.isnan(score), score if crit.maximize else -score, -np.inf
            )
            if keep_all:
                for k in range(len(tp)):
                    a, b = divmod(k, len(gj))
                    all_counts[(float(gi[a]), float(gj[b]), key[0], key[1], key[2])] = (
                        int(tp[k]),
                        int(fp[k]),
                    )
            best = np.argsort(-score, kind="stable")[:top_k]
            for k in best:
                if np.isfinite(score[k]):
                    a, b = divmod(int(k), len(gj))
                    pool.append(
                        (
                            float(score[k]),
                            -int(fp[k]),
                            int(tp[k]),
                            (fi, fj, float(gi[a]), float(gj[b]), key),
                        )
                    )
        if progress is not None:
            progress((done + 1) / len(pair_list))
    pool.sort(key=lambda t: (t[0], t[1], t[2]), reverse=True)
    candidates = []
    for best_score, _negfp, _tp, (fi, fj, ti, tj, (oi, oj, combo)) in pool[:top_k]:
        c1, c2 = Condition(fi, oi, ti), Condition(fj, oj, tj)
        clauses = [[c1, c2]] if combo == "AND" else [[c1], [c2]]
        rule = RuleModel(clauses, tuple(names))
        pred = rule.predict(X)
        train = _metrics(int((pred & (y == 1)).sum()), int((pred & (y != 1)).sum()), P, N)
        val = None
        if X_val is not None and y_val is not None:
            pv = rule.predict(X_val)
            val = _metrics(
                int((pv & (y_val == 1)).sum()),
                int((pv & (y_val != 1)).sum()),
                int((y_val == 1).sum()),
                int((y_val != 1).sum()),
            )
        natural = best_score if crit.maximize else -best_score
        candidates.append(Candidate(rule, float(natural), train, val))
    return SearchResult(candidates, spec.name, len(pair_list), all_counts)
