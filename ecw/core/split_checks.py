"""Representativeness checks, run on every split change (spec §7.3)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.stats import ks_2samp

from ecw.core.split import PART_NAMES

MIN_PER_CLASS_WARN = 30
MIN_PER_CLASS_ERROR = 5
PREVALENCE_DRIFT = 0.30  # relative
DRIFT_ALPHA = 0.01  # after Holm correction


@dataclass(frozen=True)
class CheckResult:
    key: str
    status: str  # pass | warn | error | not_applicable
    message: str
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def blocks_fit(self) -> bool:
        return self.status == "error"


def min_class_counts(assignment: NDArray[np.int8], y: NDArray[np.int8]) -> CheckResult:
    counts = {}
    worst = "pass"
    for part, name in enumerate(PART_NAMES):
        m = assignment == part
        pos, neg = int((m & (y == 1)).sum()), int((m & (y != 1)).sum())
        counts[name] = {"positives": pos, "negatives": neg}
        low = min(pos, neg)
        if low < MIN_PER_CLASS_ERROR:
            worst = "error"
        elif low < MIN_PER_CLASS_WARN and worst != "error":
            worst = "warn"
    msg = {
        "pass": "Every part has at least 30 true and 30 false events.",
        "warn": "A part has fewer than 30 true or false events; its numbers will be uncertain.",
        "error": "A part has fewer than 5 true or false events; change the split before fitting.",
    }[worst]
    return CheckResult("min_class_counts", worst, msg, {"counts": counts})


def prevalence_drift(assignment: NDArray[np.int8], y: NDArray[np.int8]) -> CheckResult:
    overall = float((y == 1).mean())
    empty = [name for part, name in enumerate(PART_NAMES) if not (assignment == part).any()]
    if empty:
        return CheckResult(
            "prevalence_drift",
            "error",
            f"{', '.join(empty)} has no events; change the split.",
            {"empty": empty},
        )
    if overall in (0.0, 1.0):
        return CheckResult(
            "prevalence_drift",
            "not_applicable",
            "The data has only one class, so prevalence cannot drift.",
        )
    drift = {}
    for part, name in enumerate(PART_NAMES):
        m = assignment == part
        prev = float((y[m] == 1).mean()) if m.any() else float("nan")
        drift[name] = {"prevalence": prev, "relative": abs(prev - overall) / overall}
    bad = [n for n, d in drift.items() if d["relative"] > PREVALENCE_DRIFT + 1e-12]
    if bad:
        return CheckResult(
            "prevalence_drift",
            "warn",
            f"The share of true events in {', '.join(bad)} differs from the "
            "whole dataset by more than 30%.",
            {"parts": drift, "overall": overall},
        )
    return CheckResult(
        "prevalence_drift",
        "pass",
        "Every part has a similar share of true events.",
        {"parts": drift, "overall": overall},
    )


def holm(p: NDArray[np.float64]) -> NDArray[np.float64]:
    """Holm step-down adjusted p-values."""
    p = np.asarray(p, dtype=np.float64)
    m = len(p)
    order = np.argsort(p)
    adj = np.empty(m)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, (m - rank) * p[i])
        adj[i] = min(1.0, running)
    return adj


def feature_drift(
    assignment: NDArray[np.int8], X: NDArray[np.float64], names: list[str]
) -> CheckResult:
    """Two-sample KS test, Train vs Test, per feature; flagged at p < 0.01 after Holm."""
    train, test = assignment == 0, assignment == 2
    if not train.any() or not test.any():
        return CheckResult(
            "feature_drift",
            "not_applicable",
            "Train or Test has no events, so their distributions cannot be compared.",
        )
    p_raw: dict[str, float] = {}
    for j, name in enumerate(names):
        a, b = X[train, j], X[test, j]
        a, b = a[~np.isnan(a)], b[~np.isnan(b)]
        if a.size and b.size:
            p_raw[name] = float(ks_2samp(a, b).pvalue)
    keys = list(p_raw)
    adj = dict(zip(keys, holm(np.array([p_raw[k] for k in keys])), strict=True)) if keys else {}
    flagged = [k for k in keys if adj[k] < DRIFT_ALPHA]
    status = "warn" if flagged else "pass"
    msg = (
        f"Train and Test distributions differ for: {', '.join(flagged)}."
        if flagged
        else "Train and Test look alike for every feature."
    )
    return CheckResult(
        "feature_drift", status, msg, {"flagged": flagged, "p_raw": p_raw, "p_holm": adj}
    )


def group_leakage(assignment: NDArray[np.int8], groups: NDArray[np.int64] | None) -> CheckResult:
    if groups is None:
        return CheckResult(
            "group_leakage",
            "not_applicable",
            "No group column is mapped, so leakage between parts cannot be checked.",
        )
    leaked = [g for g in np.unique(groups) if len(np.unique(assignment[groups == g])) > 1]
    if leaked:
        shown = [str(g) for g in leaked[:10]]
        return CheckResult(
            "group_leakage",
            "warn",
            f"{len(leaked)} groups have events in more than one part; results "
            "will look better than they are. Use a grouped split.",
            {"groups": shown, "count": len(leaked)},
        )
    return CheckResult("group_leakage", "pass", "No group appears in more than one part.")


def duplicates_across_parts(assignment: NDArray[np.int8], X: NDArray[np.float64]) -> CheckResult:
    """Identical feature vectors in Train and Test (missing values in the same place match)."""

    def keys(rows: NDArray[np.float64]) -> list[bytes]:
        filled = np.where(np.isnan(rows), 0.0, rows) + 0.0  # + 0.0 turns -0.0 into 0.0
        mask = np.isnan(rows)
        return [r.tobytes() + m.tobytes() for r, m in zip(filled, mask, strict=True)]

    train = set(keys(X[assignment == 0]))
    count = sum(k in train for k in keys(X[assignment == 2]))
    if count:
        return CheckResult(
            "duplicates_across_parts",
            "warn",
            f"{count} Test events repeat a Train event exactly.",
            {"count": count},
        )
    return CheckResult(
        "duplicates_across_parts", "pass", "No Test event repeats a Train event.", {"count": 0}
    )


def run_checks(
    assignment: NDArray[np.int8],
    y: NDArray[np.int8],
    X: NDArray[np.float64],
    names: list[str],
    groups: NDArray[np.int64] | None = None,
) -> list[CheckResult]:
    return [
        min_class_counts(assignment, y),
        prevalence_drift(assignment, y),
        feature_drift(assignment, X, names),
        group_leakage(assignment, groups),
        duplicates_across_parts(assignment, X),
    ]
