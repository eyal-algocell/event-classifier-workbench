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

from ecw.core.exceptions import EcwError

DELIMITERS = ("\t", ";", "|", ",")  # preference order when several are consistent
_COMMA_DECIMAL = re.compile(r"^\s*[-+]?\d+,\d+\s*$")
_POINT_DECIMAL = re.compile(r"^\s*[-+]?\d*\.\d+\s*$")


EXCEL_SUFFIXES = (".xlsx", ".xlsm", ".xls")

# Spec §15 file limits.
MAX_BYTES = 200 * 2**20
MAX_ROWS = 1_000_000
MAX_COLS = 500


@dataclass(frozen=True)
class Limits:
    max_bytes: int = MAX_BYTES
    max_rows: int = MAX_ROWS
    max_cols: int = MAX_COLS


class TableReadError(EcwError):
    """The file cannot be read as a table. ``rule`` is the validation rule it violates."""

    code = "table_read"

    def __init__(self, message: str, *, rule: str = "V1", action: str = "") -> None:
        super().__init__(message)
        self.rule = rule
        self.action = action or "Check that the file is a table with one header row and try again."


class SheetChoiceRequired(TableReadError):
    """The workbook has several sheets; the user must pick one (spec §4)."""

    code = "sheet_required"

    def __init__(self, sheets: list[str]) -> None:
        super().__init__(
            f"The workbook has {len(sheets)} sheets: {', '.join(sheets)}.",
            rule="sheet",
            action="Choose the sheet that holds the events.",
        )
        self.sheets = sheets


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
    # Per-column parse results, filled lazily by ecw.core.mapping.parsed(); not part of
    # the table's identity.
    cache: dict[str, object] = field(default_factory=dict, compare=False, repr=False)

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
    for bom, codec in ((b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be")):
        if data.startswith(bom):  # Excel's "Unicode Text" export
            try:
                return data[len(bom) :].decode(codec), codec
            except UnicodeDecodeError as e:
                raise TableReadError(
                    "The file starts like UTF-16 text but cannot be decoded."
                ) from e
    if b"\x00" in data[:4096]:
        raise TableReadError(
            "The file contains NUL bytes: it looks like UTF-16 text without a byte-order mark.",
            action="Save the file as CSV (UTF-8) and load it again.",
        )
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
    row_ids: NDArray[np.int64] | None = None,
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
    if row_ids is None:
        row_ids = np.arange(2, len(body) + 2, dtype=np.int64)
    return RawTable(columns, body, row_ids, source, delimiter, encoding, sheet, tuple(notes))


def _excel_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float):
        return repr(value)
    if hasattr(value, "isoformat"):
        return str(value.isoformat())
    return str(value)


def list_sheets(path: Path) -> list[str]:
    path = Path(path)
    if path.suffix.lower() == ".xls":
        import xlrd

        try:
            return [str(n) for n in xlrd.open_workbook(str(path), on_demand=True).sheet_names()]
        except Exception as e:  # xlrd raises IndexError, struct.error, ... on damaged files
            raise TableReadError(
                "The file is not a readable Excel workbook.",
                action="Open it in Excel and save it as .xlsx, or export it as CSV.",
            ) from e
    import openpyxl

    try:
        wb = openpyxl.load_workbook(path, read_only=True)
    except Exception as e:  # openpyxl raises several unrelated types for bad files
        raise TableReadError(
            "The file is not a readable Excel workbook.",
            action="Open it in Excel and save it as .xlsx, or export it as CSV.",
        ) from e
    try:
        return list(wb.sheetnames)
    finally:
        wb.close()


def _pick_sheet(sheets: list[str], sheet: str | None) -> str:
    if sheet is None:
        if len(sheets) > 1:
            raise SheetChoiceRequired(sheets)
        return sheets[0]
    if sheet not in sheets:
        raise TableReadError(
            f"The workbook has no sheet named '{sheet}'.",
            action=f"Choose one of: {', '.join(sheets)}.",
        )
    return sheet


def _merged_ranges(path: Path, sheet: str) -> list[str]:
    """Merged-cell ranges of one sheet, read from the sheet XML (read-only mode hides them)."""
    import zipfile

    import openpyxl

    wb = openpyxl.load_workbook(path, read_only=True)
    try:
        ws = wb[sheet]
        xml_path = getattr(ws, "_worksheet_path", None)
    finally:
        wb.close()
    if not xml_path:
        return []
    with zipfile.ZipFile(path) as z:
        body = z.read(str(xml_path).lstrip("/")).decode("utf-8", "replace")
    return re.findall(r'<mergeCell ref="([A-Z]+[0-9]+:[A-Z]+[0-9]+)"', body)


def _xlsx_rows(path: Path, sheet: str) -> tuple[list[list[object]], list[str]]:
    """Cell values (cached results for formulas) and formula cells lacking a cached value."""
    import openpyxl
    from openpyxl.utils import get_column_letter

    values_wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    formula_wb = openpyxl.load_workbook(path, read_only=True, data_only=False)
    try:
        rows: list[list[object]] = [list(r) for r in values_wb[sheet].iter_rows(values_only=True)]
        uncached: list[str] = []
        for r_idx, row in enumerate(formula_wb[sheet].iter_rows(min_row=1, values_only=True)):
            for c_idx, v in enumerate(row):
                if isinstance(v, str) and v.startswith("="):
                    cached = rows[r_idx][c_idx] if c_idx < len(rows[r_idx]) else None
                    if cached is None:
                        uncached.append(f"{get_column_letter(c_idx + 1)}{r_idx + 1}")
    finally:
        values_wb.close()
        formula_wb.close()
    return rows, uncached


def read_excel(path: Path, data: bytes, sheet: str | None) -> RawTable:
    sheets = list_sheets(path)
    if not sheets:
        raise TableReadError("The workbook has no sheets.")
    chosen = _pick_sheet(sheets, sheet)
    notes: list[Note] = []
    if path.suffix.lower() == ".xls":
        import xlrd

        try:
            book = xlrd.open_workbook(str(path))
            ws = book.sheet_by_name(chosen)
        except Exception as e:
            raise TableReadError(
                "The file is not a readable Excel workbook.",
                action="Open it in Excel and save it as .xlsx, or export it as CSV.",
            ) from e
        rows: list[list[object]] = []
        for r in range(ws.nrows):
            row: list[object] = []
            for cell in ws.row(r):
                if cell.ctype == xlrd.XL_CELL_BOOLEAN:
                    row.append(bool(cell.value))
                elif cell.ctype == xlrd.XL_CELL_EMPTY:
                    row.append(None)
                else:
                    row.append(cell.value)
            rows.append(row)
    else:
        rows, uncached = _xlsx_rows(path, chosen)
        if uncached:
            shown = ", ".join(uncached[:5])
            raise TableReadError(
                f"{len(uncached)} formula cell(s) have no saved result (e.g. {shown}).",
                action="Open the file in Excel, let it calculate, save it, and load it again.",
            )
        merged = [m for m in _merged_ranges(path, chosen) if re.fullmatch(r"[A-Z]+1:[A-Z]+1", m)]
        if merged:
            notes.append(
                Note(
                    "merged_header",
                    "Merged header cells were split; the extra columns were given generated names.",
                    ", ".join(merged),
                )
            )
    # Keep each row's sheet row number (1-based) so row IDs match what Excel shows (N24);
    # empty rows are skipped but do not renumber the rows after them.
    numbered = [(i + 1, r) for i, r in enumerate(rows) if any(v is not None and v != "" for v in r)]
    if not numbered:
        raise TableReadError("The sheet is empty.")
    width = max(len(r) for _, r in numbered)
    text = [[_excel_text(v) for v in r] + [""] * (width - len(r)) for _, r in numbered]
    columns, renamed = _unique_headers(text[0])
    body = pd.DataFrame(text[1:], columns=list(columns), dtype=str)
    ids = np.array([n for n, _ in numbered[1:]], dtype=np.int64)
    return _finish(
        body, columns, renamed, source_info(path, data), sheet=chosen, notes=notes, row_ids=ids
    )


def _mb(n: int) -> str:
    return f"{n / 2**20:,.0f} MB"


def _check_size(path: Path, limits: Limits) -> None:
    size = path.stat().st_size
    if size > limits.max_bytes:
        raise TableReadError(
            f"The file is {_mb(size)}; the limit is {_mb(limits.max_bytes)}.",
            rule="limit",
            action="Split the file, or keep only the label and feature columns, and load it again.",
        )


def _check_shape(table: RawTable, limits: Limits) -> RawTable:
    if len(table.columns) > limits.max_cols:
        raise TableReadError(
            f"The table has {len(table.columns):,} columns; the limit is {limits.max_cols:,}.",
            rule="limit",
            action="Remove columns you do not need and load the file again.",
        )
    if table.n_rows > limits.max_rows:
        raise TableReadError(
            f"The table has {table.n_rows:,} rows; the limit is {limits.max_rows:,}.",
            rule="limit",
            action="Load a sample or a subset of the rows.",
        )
    return table


def read_table(path: Path, *, sheet: str | None = None, limits: Limits | None = None) -> RawTable:
    """Read a CSV, TSV, XLSX or XLS file into a :class:`RawTable` of strings.

    Files above the spec §15 limits are refused with a clear message; the size check
    runs before anything is parsed.
    """
    path = Path(path)
    limits = limits or Limits()
    _check_size(path, limits)
    data = path.read_bytes()
    if path.suffix.lower() in EXCEL_SUFFIXES:
        return _check_shape(read_excel(path, data, sheet), limits)
    return _check_shape(read_csv_bytes(data, path), limits)
