"""Validation rules V1–V12 (spec §4 "Validation rules").

Each rule yields a :class:`Finding`: an error blocks analysis, a warning is shown and
acknowledged once, info is shown. :func:`validate` never raises on a table the reader
returned; problems become findings.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from ecw.core.correlate import pairwise_pearson, pairwise_spearman
from ecw.core.io import RawTable, TableReadError
from ecw.core.mapping import MISSING_TOKENS, ColumnMapping, parsed, type_column

MIN_CLASS_ERROR = 10  # V3: error below 10 rows in a class
MIN_CLASS_WARNING = 30  # V3: warning below 30
SENTINEL_PERCENT = 5  # V7: one value on more than 5% of rows at a column extreme
NEAR_CONSTANT_PERCENT = 99  # V9: one value on more than 99% of rows
IMBALANCE_SHARE = 0.05  # V11: minority class below 5%
PR_PROMOTION_PREVALENCE = 0.10  # spec §5.2: PR curve promoted below 10% (N09)
CORRELATION_LIMIT = 0.95  # V12: |Pearson| or |Spearman| above 0.95
_EPS = 1e-12  # "above 0.95" must not fire on 0.95 plus rounding noise


class Severity(StrEnum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: Severity
    message: str
    rows: int = 0
    columns: tuple[str, ...] = ()
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ValidationReport:
    findings: tuple[Finding, ...]

    @property
    def errors(self) -> tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.severity == Severity.ERROR)

    @property
    def analysis_allowed(self) -> bool:
        return not self.errors

    def by_rule(self, rule: str) -> Finding | None:
        return next((f for f in self.findings if f.rule == rule), None)


def finding_from_read_error(err: TableReadError) -> Finding:
    return Finding(err.rule, Severity.ERROR, str(err), details={"action": err.action})


def label_cells(table: RawTable, mapping: ColumnMapping) -> pd.Series:
    """Label cells trimmed and case-folded; missing tokens become ''."""
    assert mapping.label is not None
    folded = table.frame[mapping.label].astype(str).str.strip().str.casefold()
    return folded.where(~folded.isin(MISSING_TOKENS), "")


def _fmt_counts(counts: dict[str, int]) -> str:
    return ", ".join(f"{v or '(empty)'} ({n:,})" for v, n in counts.items())


def _missing_columns(table: RawTable, mapping: ColumnMapping) -> list[Finding]:
    gone = [c for c in mapping.roles if c not in table.frame.columns]
    if not gone:
        return []
    return [
        Finding(
            "mapping",
            Severity.ERROR,
            f"The mapping names columns that are not in this file: {', '.join(gone)}.",
            columns=tuple(gone),
            details={"action": "Check the column mapping against the loaded file."},
        )
    ]


def _check_mapping(mapping: ColumnMapping) -> list[Finding]:
    out: list[Finding] = []
    if mapping.label is None:
        out.append(
            Finding(
                "mapping",
                Severity.ERROR,
                "Choose the label column: the one column that says whether each "
                "event is true or false.",
            )
        )
    if not mapping.features:
        out.append(
            Finding(
                "mapping", Severity.ERROR, "Choose at least one feature column (a numeric column)."
            )
        )
    return out


def _check_labels(table: RawTable, mapping: ColumnMapping) -> list[Finding]:
    out: list[Finding] = []
    labels = label_cells(table, mapping)
    missing = int((labels == "").sum())
    if missing:
        out.append(
            Finding(
                "V4",
                Severity.WARNING,
                f"{missing:,} rows have no label; they are left out of the analysis.",
                rows=missing,
                columns=(mapping.label or "",),
            )
        )
    present = labels[labels != ""]
    counts = dict(sorted(Counter(present).items(), key=lambda kv: (-kv[1], kv[0])))
    if mapping.positive is not None and len(counts) == 2 and mapping.positive not in counts:
        out.append(
            Finding(
                "mapping",
                Severity.ERROR,
                f"The positive value '{mapping.positive}' does not occur in label column "
                f"'{mapping.label}' (values: {', '.join(counts)}).",
                columns=(mapping.label or "",),
            )
        )
    if len(counts) != 2:
        out.append(
            Finding(
                "V2",
                Severity.ERROR,
                f"The label needs exactly 2 values; column '{mapping.label}' has {len(counts)}: "
                f"{_fmt_counts(counts) or 'none'}.",
                columns=(mapping.label or "",),
                details={"values": counts},
            )
        )
        return out
    smallest = min(counts.values())
    if smallest < MIN_CLASS_WARNING:
        severity = Severity.ERROR if smallest < MIN_CLASS_ERROR else Severity.WARNING
        limit = MIN_CLASS_ERROR if severity == Severity.ERROR else MIN_CLASS_WARNING
        out.append(
            Finding(
                "V3",
                severity,
                f"A class has {smallest:,} rows (fewer than {limit}): {_fmt_counts(counts)}.",
                columns=(mapping.label or "",),
                details={"counts": counts},
            )
        )
    return out


def _check_missing_features(table: RawTable, mapping: ColumnMapping) -> list[Finding]:
    counts: dict[str, int] = {}
    for f in mapping.features:
        _values, missing, _bad = parsed(table, f)
        if int(missing.sum()):
            counts[f] = int(missing.sum())
    if not counts:
        return []
    total = sum(counts.values())
    return [
        Finding(
            "V5",
            Severity.WARNING,
            f"{total:,} feature values are missing in {len(counts)} column(s). By default a row "
            "is left out only of the analysis of the feature it is missing.",
            rows=total,
            columns=tuple(counts),
            details={"counts": counts},
        )
    ]


def _numeric(table: RawTable, column: str) -> NDArray[np.float64]:
    return parsed(table, column)[0]


def is_near_constant(values: NDArray[np.float64], n_rows: int) -> bool:
    """V9: one value on more than 99% of rows (missing cells count as rows, not values)."""
    finite = values[~np.isnan(values)]
    if finite.size == 0:
        return True
    _, counts = np.unique(finite, return_counts=True)
    # Integer comparison: 0.99 * 1000 is not exactly 990 in floating point.
    return bool(counts.max() * 100 > NEAR_CONSTANT_PERCENT * n_rows) or len(counts) == 1


def sentinel_value(values: NDArray[np.float64], n_rows: int) -> float | None:
    """V7 (with N20): a value on more than 5% of rows at a column extreme, isolated from the rest.

    Needs at least 3 distinct values, and the gap between the extreme value and its
    nearest neighbour must exceed the range of all the other values, so a legitimate
    mode at the edge (zero in a count column) is not called a sentinel.
    """
    finite = values[np.isfinite(values)]
    uniq, counts = np.unique(finite, return_counts=True)
    if len(uniq) < 3 or is_near_constant(values, n_rows):
        return None
    for idx, neighbour, rest in ((0, 1, uniq[1:]), (-1, -2, uniq[:-1])):
        if counts[idx] * 100 > SENTINEL_PERCENT * n_rows:
            gap = abs(float(uniq[idx] - uniq[neighbour]))
            if gap > float(rest.max() - rest.min()):
                return float(uniq[idx])
    return None


def detect_sentinels(table: RawTable, mapping: ColumnMapping) -> dict[str, float]:
    found: dict[str, float] = {}
    for f in mapping.features:
        v = sentinel_value(_numeric(table, f), table.n_rows)
        if v is not None:
            found[f] = v
    return found


def _check_values(table: RawTable, mapping: ColumnMapping) -> list[Finding]:
    out: list[Finding] = []
    inf_counts: dict[str, int] = {}
    bad_counts: dict[str, int] = {}
    examples: dict[str, list[tuple[str, int]]] = {}
    for f in mapping.features:
        t = type_column(table.frame[f], table.row_ids, parsed(table, f))
        values = _numeric(table, f)
        if n_inf := int(np.isinf(values).sum()):
            inf_counts[f] = n_inf
        if t.n_non_numeric:
            bad_counts[f] = t.n_non_numeric
            examples[f] = t.non_numeric_examples
    if inf_counts:
        out.append(
            Finding(
                "V6",
                Severity.WARNING,
                f"{sum(inf_counts.values()):,} infinite values; they are treated as missing unless "
                "you choose to clip them to the column's finite minimum and maximum.",
                rows=sum(inf_counts.values()),
                columns=tuple(inf_counts),
                details={"counts": inf_counts},
            )
        )
    sentinels = detect_sentinels(table, mapping)
    if sentinels:
        counts = {f: int((_numeric(table, f) == v).sum()) for f, v in sentinels.items()}
        listing = ", ".join(f"{v:g} in '{f}' ({counts[f]:,} rows)" for f, v in sentinels.items())
        out.append(
            Finding(
                "V7",
                Severity.WARNING,
                f"Possible placeholder values: {listing}. Confirm whether they mean 'missing'.",
                rows=sum(counts.values()),
                columns=tuple(sentinels),
                details={"sentinels": sentinels, "counts": counts},
            )
        )
    if bad_counts:
        out.append(
            Finding(
                "V8",
                Severity.WARNING,
                f"{sum(bad_counts.values()):,} text values in numeric columns are treated as "
                "missing.",
                rows=sum(bad_counts.values()),
                columns=tuple(bad_counts),
                details={"counts": bad_counts, "examples": examples},
            )
        )
    return out


def pr_promoted(prevalence: float) -> bool:
    """Spec §5.2: the PR curve leads when the minority class is below 10%."""
    return min(prevalence, 1.0 - prevalence) < PR_PROMOTION_PREVALENCE


def _feature_frame(table: RawTable, mapping: ColumnMapping) -> pd.DataFrame:
    data = {f: _numeric(table, f) for f in mapping.features}
    return pd.DataFrame(data).replace([np.inf, -np.inf], np.nan)


def _check_structure(table: RawTable, mapping: ColumnMapping) -> list[Finding]:
    out: list[Finding] = []
    frame = _feature_frame(table, mapping)
    constant = [f for f in mapping.features if is_near_constant(_numeric(table, f), table.n_rows)]
    if constant:
        out.append(
            Finding(
                "V9",
                Severity.WARNING,
                f"{len(constant)} feature(s) have one value on more than 99% of rows: "
                f"{', '.join(constant)}. They stay visible but are left out of the ranking.",
                columns=tuple(constant),
                details={"excluded_from_ranking": constant},
            )
        )
    if mapping.label is not None and mapping.features:
        keyed = frame.copy()
        keyed["__label__"] = label_cells(table, mapping).to_numpy()
        dups = int(keyed.duplicated(keep="first").sum())
        if dups:
            out.append(
                Finding(
                    "V10",
                    Severity.WARNING,
                    f"{dups:,} rows repeat an earlier row exactly (all features and the label). "
                    "They are kept.",
                    rows=dups,
                    details={"count_convention": "extra_copies"},
                )
            )
    if mapping.label is not None and mapping.positive is not None:
        labels = label_cells(table, mapping)
        present = labels[labels != ""]
        if len(present) and present.nunique() == 2:
            share = float((present == mapping.positive).mean())
            minority = min(share, 1.0 - share)
            if minority < IMBALANCE_SHARE:
                out.append(
                    Finding(
                        "V11",
                        Severity.INFO,
                        f"The minority class is {minority:.1%} of rows. The PR curve is shown "
                        "first on the single-feature screen.",
                        details={"minority_share": minority},
                    )
                )
    usable = [f for f in mapping.features if f not in constant]
    if len(usable) >= 2:
        sub = frame[usable]
        values = sub.to_numpy(dtype=np.float64)
        pearson = pairwise_pearson(values)
        spearman = pairwise_spearman(values)
        pairs: list[dict[str, Any]] = []
        names: list[tuple[str, str]] = []
        for i, a in enumerate(usable):
            for j in range(i + 1, len(usable)):
                rp, rs = float(pearson[i, j]), float(spearman[i, j])
                if max(abs(rp), abs(rs)) > CORRELATION_LIMIT + _EPS:
                    pairs.append({"pair": [a, usable[j]], "pearson": rp, "spearman": rs})
                    names.append((a, usable[j]))
        if pairs:
            listing = ", ".join(f"{a} ~ {b}" for a, b in names)
            out.append(
                Finding(
                    "V12",
                    Severity.INFO,
                    f"Highly correlated features: {listing}. Linear models that use both will "
                    "show a collinearity warning.",
                    columns=tuple(sorted({c for pair in names for c in pair})),
                    details={"pairs": pairs},
                )
            )
    return out


def excluded_from_ranking(report: ValidationReport) -> set[str]:
    v9 = report.by_rule("V9")
    return set(v9.details["excluded_from_ranking"]) if v9 else set()


def validate(table: RawTable, mapping: ColumnMapping) -> ValidationReport:
    if gone := _missing_columns(table, mapping):  # e.g. a restored session, another file
        return ValidationReport(tuple(gone))
    findings = _check_mapping(mapping)
    if mapping.label is not None:
        findings += _check_labels(table, mapping)
    findings += _check_missing_features(table, mapping)
    findings += _check_values(table, mapping)
    findings += _check_structure(table, mapping)
    return ValidationReport(tuple(findings))
