"""Write synthetic datasets as CSV and XLSX (spec §12.1).

CSV: UTF-8 without BOM, comma-separated, LF line endings, one header row. Floats are
rounded to 6 decimals and written in shortest round-trip form; a missing value is an
empty cell; text cells (the defects of D13) are written as they are. Output is
byte-identical for the same dataset and seed.

XLSX: the same cells, one sheet, numbers as numbers. Workbook timestamps are fixed so
the file is reproducible too.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import math
import re
from pathlib import Path

import openpyxl

from ecw.synth.registry import SynthDataset
from ecw.synth.truth import write_truth

DECIMALS = 6
_FIXED_TIME = dt.datetime(2026, 11, 20, 0, 0, 0)


def _cell(value: object) -> object:
    """Python value for one cell: float, int, str, or None for missing."""
    if value is None:
        return None
    if isinstance(value, str):
        return value or None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    f = float(value)  # type: ignore[arg-type]
    if math.isnan(f):
        return None
    if math.isinf(f):
        return "inf" if f > 0 else "-inf"
    if f.is_integer() and type(value).__name__.startswith("int"):
        return int(f)
    return round(f, DECIMALS)


def _text(value: object) -> str:
    v = _cell(value)
    if v is None:
        return ""
    return repr(v) if isinstance(v, float) else str(v)


def csv_bytes(ds: SynthDataset) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(list(ds.frame.columns))
    for row in ds.frame.itertuples(index=False, name=None):
        writer.writerow([_text(v) for v in row])
    return buf.getvalue().encode("utf-8")


def write_csv(ds: SynthDataset, path: Path) -> None:
    path.write_bytes(csv_bytes(ds))


def write_xlsx(ds: SynthDataset, path: Path) -> None:
    wb = openpyxl.Workbook(write_only=True)
    ws = wb.create_sheet(ds.id)
    ws.append(list(ds.frame.columns))
    for row in ds.frame.itertuples(index=False, name=None):
        ws.append([_cell(v) for v in row])
    wb.properties.created = _FIXED_TIME
    wb.properties.modified = _FIXED_TIME
    wb.properties.creator = "ecw.synth"
    buf = io.BytesIO()
    wb.save(buf)
    path.write_bytes(_normalize_zip(buf.getvalue()))


_MODIFIED_RE = re.compile(rb"(<dcterms:modified[^>]*>)[^<]*(</dcterms:modified>)")


def _normalize_zip(data: bytes) -> bytes:
    """Rewrite the archive so output is byte-stable.

    Member timestamps are fixed, and ``dcterms:modified`` is reset: openpyxl stamps it
    with the current time on save, whatever the workbook property says.
    """
    import zipfile

    stamp = _FIXED_TIME.strftime("%Y-%m-%dT%H:%M:%SZ").encode()

    src = zipfile.ZipFile(io.BytesIO(data))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            fixed = zipfile.ZipInfo(info.filename, date_time=_FIXED_TIME.timetuple()[:6])
            fixed.compress_type = zipfile.ZIP_DEFLATED
            fixed.external_attr = info.external_attr
            body = src.read(info.filename)
            if info.filename == "docProps/core.xml":
                body = _MODIFIED_RE.sub(rb"\g<1>" + stamp + rb"\g<2>", body)
            dst.writestr(fixed, body)
    return out.getvalue()


def write_dataset(ds: SynthDataset, out_dir: Path, *, formats: tuple[str, ...] = ("csv",)) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    if "csv" in formats:
        write_csv(ds, out_dir / f"{ds.id}.csv")
    if "xlsx" in formats:
        write_xlsx(ds, out_dir / f"{ds.id}.xlsx")
    write_truth(out_dir / f"{ds.id}.truth.json", ds.truth)
