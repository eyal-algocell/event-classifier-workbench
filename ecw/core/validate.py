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

import pandas as pd

from ecw.core.io import RawTable, TableReadError
from ecw.core.mapping import MISSING_TOKENS, ColumnMapping, parse_numeric

MIN_CLASS_ERROR = 10  # V3: error below 10 rows in a class
MIN_CLASS_WARNING = 30  # V3: warning below 30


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
        _values, missing, _bad = parse_numeric(table.frame[f])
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


def validate(table: RawTable, mapping: ColumnMapping) -> ValidationReport:
    findings = _check_mapping(mapping)
    if mapping.label is not None:
        findings += _check_labels(table, mapping)
    findings += _check_missing_features(table, mapping)
    return ValidationReport(tuple(findings))
