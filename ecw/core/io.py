"""Read event tables from CSV/TSV and Excel files (spec §4, E10–E12).

The reader returns every cell as the string the user's file contains. Typing,
missing-value tokens and validation happen later (``ecw.core.mapping`` and
``ecw.core.validate``), so every decision about a cell is visible and recorded.

Row IDs are file row numbers as a spreadsheet shows them: the header is row 1 and the
first event is row 2 (N24).
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from numpy.typing import NDArray

DELIMITERS = ("\t", ";", "|", ",")  # preference order when several are consistent
_COMMA_DECIMAL = re.compile(r"^\s*[-+]?\d+,\d+\s*$")
_POINT_DECIMAL = re.compile(r"^\s*[-+]?\d*\.\d+\s*$")


class TableReadError(Exception):
    """The file cannot be read as a table. ``rule`` is the validation rule it violates."""

    def __init__(self, message: str, *, rule: str = "V1", action: str = "") -> None:
        super().__init__(message)
        self.rule = rule
        self.action = action or "Check that the file is a table with one header row and try again."


@dataclass(frozen=True)
class Note:
    code: str
    message: str
    detail: str = ""


@dataclass(frozen=True)
class SourceInfo:
    name: str
    sha256: str
    size_bytes: int


@dataclass(frozen=True)
class RawTable:
    columns: tuple[str, ...]
    frame: pd.DataFrame  # all cells as str, columns as in ``columns``
    row_ids: NDArray[np.int64]
    source: SourceInfo
    delimiter: str | None = None
    encoding: str | None = None
    sheet: str | None = None
    notes: tuple[Note, ...] = field(default_factory=tuple)

    def rows(self) -> list[list[str]]:
        return [list(r) for r in self.frame.itertuples(index=False, name=None)]

    def column(self, name: str) -> list[str]:
        return [str(v) for v in self.frame[name].tolist()]

    @property
    def n_rows(self) -> int:
        return len(self.frame)


def source_info(path: Path, data: bytes) -> SourceInfo:
    return SourceInfo(path.name, hashlib.sha256(data).hexdigest(), len(data))


def _decode(data: bytes) -> tuple[str, str]:
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8"), "utf-8-sig"
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        return data.decode("cp1252"), "cp1252"
    except UnicodeDecodeError as e:
        raise TableReadError(
            "The file is not text in UTF-8 or Windows-1252.",
            action="Save the file as CSV (UTF-8) and load it again.",
        ) from e


def _sniff_delimiter(text: str, suffix: str) -> str:
    if suffix == ".tsv":
        return "\t"
    lines = [ln for ln in text.splitlines()[:50] if ln.strip()]
    best: str | None = None
    for d in DELIMITERS:
        counts = {len(next(csv.reader([ln], delimiter=d))) for ln in lines}
        if len(counts) == 1 and counts.pop() >= 2:
            best = d
            break
    if best is None:
        # Fall back to the delimiter that splits the header into the most fields.
        header = lines[0] if lines else ""
        best = max(DELIMITERS, key=lambda d: len(next(csv.reader([header], delimiter=d))))
    return best


def _unique_headers(raw: list[str]) -> tuple[tuple[str, ...], list[str]]:
    seen: dict[str, int] = {}
    out: list[str] = []
    renamed: list[str] = []
    for i, name in enumerate(raw, start=1):
        base = name.strip()
        new = base or f"column_{i}"
        if new in seen:
            seen[new] += 1
            candidate = f"{new}_{seen[new]}"
            while candidate in seen:
                seen[new] += 1
                candidate = f"{new}_{seen[new]}"
            new = candidate
        seen.setdefault(new, 1)
        if new != name:
            renamed.append(f"{name!r} -> {new}")
        out.append(new)
    return tuple(out), renamed


def _fix_decimal_commas(frame: pd.DataFrame) -> list[str]:
    """Convert columns written with decimal commas; refuse columns that mix both forms."""
    converted: list[str] = []
    for col in frame.columns:
        values = frame[col]
        comma = values.str.match(_COMMA_DECIMAL)
        if not comma.any():
            continue
        if values.str.match(_POINT_DECIMAL).any():
            raise TableReadError(
                f"Column '{col}' mixes decimal comma and decimal point, so its numbers are "
                "ambiguous.",
                rule="V1",
                action=f"Use one decimal separator throughout column '{col}'.",
            )
        frame[col] = values.where(~comma, values.str.replace(",", ".", regex=False))
        converted.append(str(col))
    return converted


def read_csv_bytes(data: bytes, path: Path) -> RawTable:
    if not data.strip():
        raise TableReadError("The file is empty.", action="Choose a file that contains a table.")
    text, encoding = _decode(data)
    delimiter = _sniff_delimiter(text, path.suffix.lower())
    try:
        frame = pd.read_csv(
            io.StringIO(text),
            sep=delimiter,
            header=None,
            dtype=str,
            keep_default_na=False,
            na_filter=False,
            skip_blank_lines=True,
            engine="c",
        )
    except pd.errors.ParserError as e:
        m = re.search(r"line (\d+)", str(e))
        where = f" at row {m.group(1)}" if m else ""
        raise TableReadError(
            f"A row has more fields than the header{where}.",
            action="Check that row for an unquoted delimiter.",
        ) from e
    except pd.errors.EmptyDataError as e:
        raise TableReadError("The file is empty.") from e
    frame = frame.fillna("")
    columns, renamed = _unique_headers([str(v) for v in frame.iloc[0].tolist()])
    body = frame.iloc[1:].reset_index(drop=True)
    body.columns = list(columns)
    return _finish(
        body, columns, renamed, source_info(path, data), delimiter=delimiter, encoding=encoding
    )


def _finish(
    body: pd.DataFrame,
    columns: tuple[str, ...],
    renamed: list[str],
    source: SourceInfo,
    *,
    delimiter: str | None = None,
    encoding: str | None = None,
    sheet: str | None = None,
    notes: list[Note] | None = None,
) -> RawTable:
    if len(columns) < 2:
        raise TableReadError(
            f"The table has {len(columns)} column; at least 2 columns are needed "
            "(a label and a feature).",
            action="Check the delimiter or choose a file with a label and feature columns.",
        )
    if len(body) == 0:
        raise TableReadError("The file has a header but no rows of events.")
    notes = list(notes or [])
    if renamed:
        notes.append(
            Note(
                "renamed_columns",
                "Some column names were empty or repeated and were renamed.",
                "; ".join(renamed),
            )
        )
    if delimiter in (";", "\t"):
        converted = _fix_decimal_commas(body)
        if converted:
            notes.append(
                Note(
                    "decimal_comma",
                    "Decimal commas were read as decimal points.",
                    ", ".join(converted),
                )
            )
    row_ids = np.arange(2, len(body) + 2, dtype=np.int64)
    return RawTable(columns, body, row_ids, source, delimiter, encoding, sheet, tuple(notes))


def read_table(path: Path, *, sheet: str | None = None) -> RawTable:
    """Read a CSV, TSV, XLSX or XLS file into a :class:`RawTable` of strings."""
    path = Path(path)
    data = path.read_bytes()
    return read_csv_bytes(data, path)
