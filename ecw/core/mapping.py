"""Column typing and role mapping (spec §4 "Column mapping").

The app pre-fills a mapping by inference and the user confirms it. A
:class:`ColumnMapping` is immutable: every change returns a new mapping, which keeps
undo/redo simple (spec §10.4).

Cell conventions (spec V5, V6, V8):
- missing: empty, ``NaN`` or ``null`` (case-insensitive, surrounding spaces ignored);
- infinite: ``inf``, ``infinity`` with an optional sign;
- anything else that does not parse as a number is a non-numeric string (V8),
  including ``N/A``.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from ecw.core.exceptions import EcwError
from ecw.core.io import Note, RawTable

MISSING_TOKENS = frozenset({"", "nan", "null"})
NUMERIC_SHARE = 0.95
POSITIVE_TOKENS = ("true", "1", "yes", "t", "pos")
NEGATIVE_TOKENS = ("false", "0", "no", "f", "neg")
LABEL_NAME = re.compile(r"^(label|class|gt|is_.+)$", re.IGNORECASE)


class MappingError(EcwError, ValueError):
    """An invalid mapping change."""

    code = "invalid_mapping"
    action = "Fix the column roles on the Load screen."


class Role(StrEnum):
    LABEL = "label"
    FEATURE = "feature"
    GROUP = "group"
    TIME = "time"
    METADATA = "metadata"
    IGNORE = "ignore"


_POS_INF = frozenset({"inf", "+inf", "infinity", "+infinity"})
_NEG_INF = frozenset({"-inf", "-infinity"})

Parsed = tuple[NDArray[np.float64], NDArray[np.bool_], NDArray[np.bool_]]


def parse_numeric(cells: pd.Series) -> Parsed:
    """Parse string cells: (values with NaN where not a number, missing mask, non-numeric mask).

    Fast path: most cells of a numeric column are plain numbers, which the parser reads
    as they are. Only the cells it cannot read (blanks, tokens, stray spaces, text) take
    the careful path below; a cell that parses raw is a plain number either way."""
    raw = cells.astype(str)
    direct = pd.to_numeric(raw, errors="coerce").to_numpy(dtype=np.float64)
    hard = np.isnan(direct)
    if not hard.any():
        return direct, np.zeros(len(direct), dtype=bool), np.zeros(len(direct), dtype=bool)
    if hard.all():
        return _parse_careful(raw)
    values, missing, bad = direct.copy(), np.zeros(len(direct), bool), np.zeros(len(direct), bool)
    v, m, b = _parse_careful(raw[hard])
    values[hard], missing[hard], bad[hard] = v, m, b
    return values, missing, bad


def _parse_careful(cells: pd.Series) -> Parsed:
    """Trim, then missing tokens, infinity tokens, else a number or non-numeric."""
    stripped = cells.astype(str).str.strip()
    lowered = stripped.str.lower()
    missing = lowered.isin(MISSING_TOKENS).to_numpy()
    pos_inf = lowered.isin(_POS_INF).to_numpy()
    neg_inf = lowered.isin(_NEG_INF).to_numpy()
    is_inf = pos_inf | neg_inf
    numbers = pd.to_numeric(stripped.where(~(missing | is_inf)), errors="coerce").to_numpy(
        dtype=np.float64
    )
    values = np.where(pos_inf, np.inf, np.where(neg_inf, -np.inf, numbers))
    bad = ~missing & ~is_inf & np.isnan(numbers)
    return values.astype(np.float64), missing, bad


def parsed(table: RawTable, column: str) -> Parsed:
    """``parse_numeric`` of one table column, computed once and cached on the table."""
    key = f"parsed:{column}"
    if key not in table.cache:
        table.cache[key] = parse_numeric(table.frame[column])
    result: Parsed = table.cache[key]  # type: ignore[assignment]
    return result


@dataclass(frozen=True)
class ColumnType:
    numeric: bool
    n_missing: int
    n_non_numeric: int
    non_numeric_examples: list[tuple[str, int]]
    distinct: set[str]  # trimmed, case-folded non-missing values (first 3 found)


def _distinct(cells: pd.Series, limit: int = 3) -> set[str]:
    """The first ``limit`` distinct trimmed, case-folded, non-missing values in file order.

    Only the raw distinct strings are normalised, one at a time, until enough are found:
    a numeric column of 200,000 rows needs a handful, not 200,000 strips (spec §15)."""
    out: list[str] = []
    for raw in pd.unique(cells.astype(str).to_numpy()):
        v = str(raw).strip().casefold()
        if v in MISSING_TOKENS or v in out:
            continue
        out.append(v)
        if len(out) >= limit:
            break
    return set(out)


def type_column(
    cells: pd.Series,
    row_ids: NDArray[np.int64] | None = None,
    parsed_cells: Parsed | None = None,
) -> ColumnType:
    _values, missing, bad = parsed_cells if parsed_cells is not None else parse_numeric(cells)
    present = int((~missing).sum())
    n_bad = int(bad.sum())
    numeric = present > 0 and (present - n_bad) >= NUMERIC_SHARE * present
    ids = row_ids if row_ids is not None else np.arange(2, len(cells) + 2)
    examples: list[tuple[str, int]] = []
    if n_bad:
        texts = cells[bad].astype(str).str.strip()
        first = texts.drop_duplicates(keep="first").head(5)  # vectorised, in file order
        positions = np.flatnonzero(bad)[texts.index.get_indexer(first.index)]
        examples = [(str(t), int(ids[i])) for t, i in zip(first, positions, strict=True)]
    return ColumnType(numeric, int(missing.sum()), n_bad, examples, _distinct(cells))


def _canonical_number(value: str) -> float | None:
    try:
        f = float(value)
    except ValueError:
        return None
    return f if math.isfinite(f) else None


def choose_positive(values: set[str]) -> tuple[str, bool]:
    """(positive value, needs_confirmation) for a two-valued label (spec §4)."""
    pair = sorted({v.strip().casefold() for v in values})
    for v in pair:
        if v in POSITIVE_TOKENS:
            return v, False
    nums = {v: _canonical_number(v) for v in pair}
    if all(n is not None for n in nums.values()) and sorted(nums.values()) == [0.0, 1.0]:  # type: ignore[type-var]
        return next(v for v, n in nums.items() if n == 1.0), False
    return pair[-1], True


@dataclass(frozen=True)
class ColumnMapping:
    roles: dict[str, Role]
    label: str | None
    positive: str | None
    negative: str | None
    needs_confirmation: bool = False
    notes: tuple[Note, ...] = field(default_factory=tuple)
    label_values: tuple[str, ...] = ()

    @property
    def features(self) -> tuple[str, ...]:
        return tuple(c for c, r in self.roles.items() if r == Role.FEATURE)

    def columns_with(self, role: Role) -> tuple[str, ...]:
        return tuple(c for c, r in self.roles.items() if r == role)

    def swap_positive(self) -> ColumnMapping:
        if self.positive is None or self.negative is None:
            raise MappingError("Choose a label column with two values first.")
        return replace(
            self, positive=self.negative, negative=self.positive, needs_confirmation=False
        )

    def confirm_positive(self) -> ColumnMapping:
        return replace(self, needs_confirmation=False)

    def with_role(self, column: str, role: Role) -> ColumnMapping:
        if column not in self.roles:
            raise MappingError(f"Unknown column '{column}'.")
        if role == Role.LABEL and self.label not in (None, column):
            raise MappingError(
                f"There can be only one label column; '{self.label}' is the label now."
            )
        roles = dict(self.roles)
        roles[column] = role
        label = column if role == Role.LABEL else (None if self.label == column else self.label)
        if label is None:
            return replace(
                self, roles=roles, label=None, positive=None, negative=None, label_values=()
            )
        return replace(self, roles=roles, label=label)

    def with_label(self, column: str, values: set[str] | None = None) -> ColumnMapping:
        """Make ``column`` the label; the previous label becomes ignored."""
        roles = dict(self.roles)
        if self.label is not None:
            roles[self.label] = Role.IGNORE
        roles[column] = Role.LABEL
        raw_vals = values if values is not None else set(self._label_values_hint.get(column, ()))
        vals = {v.strip().casefold() for v in raw_vals}  # labels are compared case-folded
        positive, negative, confirm = None, None, False
        if len(vals) == 2:
            positive, confirm = choose_positive(vals)
            negative = next(v for v in vals if v != positive)
        return replace(
            self,
            roles=roles,
            label=column,
            positive=positive,
            negative=negative,
            needs_confirmation=confirm,
            label_values=tuple(sorted(vals)),
        )

    @property
    def _label_values_hint(self) -> dict[str, tuple[str, ...]]:
        hints: dict[str, tuple[str, ...]] = {}
        for n in self.notes:
            if n.code == "binary_column":
                col, _, vals = n.detail.partition("=")
                hints[col] = tuple(vals.split("|"))
        return hints

    def to_json(self) -> str:
        data: dict[str, Any] = {
            "roles": {c: r.value for c, r in self.roles.items()},
            "label": self.label,
            "positive": self.positive,
            "negative": self.negative,
            "needs_confirmation": self.needs_confirmation,
            "notes": [[n.code, n.message, n.detail] for n in self.notes],
            "label_values": list(self.label_values),
        }
        return json.dumps(data, sort_keys=True)

    @classmethod
    def from_json(cls, text: str) -> ColumnMapping:
        d = json.loads(text)
        return cls(
            roles={c: Role(r) for c, r in d["roles"].items()},
            label=d["label"],
            positive=d["positive"],
            negative=d["negative"],
            needs_confirmation=d["needs_confirmation"],
            notes=tuple(Note(*n) for n in d["notes"]),
            label_values=tuple(d["label_values"]),
        )


def infer_mapping(table: RawTable) -> ColumnMapping:
    """Pre-fill roles: one label, numeric features, everything else ignored (spec §4)."""
    types = {c: type_column(table.frame[c], table.row_ids, parsed(table, c)) for c in table.columns}
    binary = {c: t.distinct for c, t in types.items() if len(t.distinct) == 2}
    notes = [
        Note("binary_column", "Column has exactly two values.", f"{c}={'|'.join(sorted(v))}")
        for c, v in binary.items()
    ]
    named = [c for c in binary if LABEL_NAME.match(c.strip())]
    label: str | None = None
    if len(named) == 1:
        label = named[0]
    elif len(binary) == 1:
        label = next(iter(binary))
    elif binary:
        notes.append(
            Note(
                "label_ambiguous",
                "Several columns could be the label; choose one.",
                ", ".join(binary),
            )
        )
    else:
        notes.append(Note("label_missing", "No column has exactly two values.", ""))
    roles = {
        c: Role.LABEL if c == label else (Role.FEATURE if types[c].numeric else Role.IGNORE)
        for c in table.columns
    }
    mapping = ColumnMapping(
        roles=roles, label=None, positive=None, negative=None, notes=tuple(notes)
    )
    if label is not None:
        mapping = mapping.with_label(label, binary[label])
    return mapping
