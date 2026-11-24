"""Contextual warnings shown next to the affected number (spec §6.4).

Each warning has a stable ``key`` (the report's caveats and the UI badges use it), a
severity, plain-language text, and what it attaches to. Other warnings join this
registry in later tasks: ``auc_ci_wide`` (M4), ``test_reused`` (M5).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ecw.core.metrics import prevalence_mismatch

MIN_EVALUATED = 30  # fewer positives or negatives than this: numbers are uncertain


@dataclass(frozen=True)
class Warning:
    key: str
    severity: str
    text: str
    attaches_to: str
    details: dict[str, Any] = field(default_factory=dict)


def small_counts(*, n_pos: int, n_neg: int, tpr_ci: tuple[float, float]) -> Warning | None:
    if n_pos >= MIN_EVALUATED and n_neg >= MIN_EVALUATED:
        return None
    lo, hi = tpr_ci
    return Warning(
        "small_counts",
        "warning",
        f"These numbers are uncertain; the 95% range for TPR is {lo:.2f}–{hi:.2f}.",
        "metrics",
        {"n_pos": n_pos, "n_neg": n_neg},
    )


def in_sample() -> Warning:
    return Warning(
        "in_sample",
        "warning",
        "In-sample result; expect lower performance on new data.",
        "threshold",
    )


def prevalence_mismatch_warning(
    data: float, deployment: float, *, precision_data: float, precision_deploy: float
) -> Warning | None:
    if not prevalence_mismatch(data, deployment):
        return None
    return Warning(
        "prevalence_mismatch",
        "warning",
        f"True events are {data:.1%} of this data but {deployment:.1%} in deployment; "
        "precision is shown for both.",
        "precision",
        {
            "precision_data": precision_data,
            "precision_deployment": precision_deploy,
            "prevalence_data": data,
            "prevalence_deployment": deployment,
        },
    )


AUC_CI_WIDTH = 0.1  # spec §6.4: warn when the AUC interval is wider than this


def auc_ci_wide(ci: tuple[float, float]) -> Warning | None:
    lo, hi = ci
    if not (hi - lo) > AUC_CI_WIDTH + 1e-12:
        return None
    return Warning(
        "auc_ci_wide",
        "warning",
        f"The 95% range for AUC is wide ({lo:.2f}–{hi:.2f}); collect more data "
        "before relying on small differences.",
        "auc",
        {"ci": [lo, hi]},
    )


def accuracy_trap(prevalence: float) -> Warning | None:
    """Spec §6.3 pitfall, shown with imbalance (minority below 10%, where PR is promoted)."""
    minority = min(prevalence, 1.0 - prevalence)
    if not minority < 0.10:
        return None
    majority_label = "false" if prevalence < 0.5 else "true"
    return Warning(
        "accuracy_trap",
        "info",
        f'Accuracy is misleading here: always saying "{majority_label}" scores '
        f"{1.0 - minority:.1%}.",
        "accuracy",
        {"prevalence": prevalence},
    )


REPEAT_WARNING = "Repeated test evaluations bias the result. Use validation to compare options."


def test_reused(count: int) -> Warning:
    """Spec §6.4/§7.4: shown once the test set has been evaluated more than once."""
    return Warning("test_reused", "warning", REPEAT_WARNING, "test", {"evaluations": count})


test_reused.__test__ = False  # type: ignore[attr-defined]  # not a pytest test


def log_out_of_domain(counts: dict[str, int], *, part: str) -> Warning | None:
    """Values outside a log transform's domain (x + c <= 0) are read as missing."""
    if not counts:
        return None
    items = [f"{n} value{'s' if n != 1 else ''} of {f}" for f, n in counts.items()]
    listed = items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]
    verb = "is" if list(counts.values()) == [1] else "are"
    return Warning(
        "log_out_of_domain",
        "warning",
        f"On {part}, {listed} {verb} outside {'its' if len(counts) == 1 else 'their'} "
        "log transform (x + c ≤ 0) "
        f"and {verb} treated as missing.",
        "model",
        {"part": part, "counts": dict(counts)},
    )
