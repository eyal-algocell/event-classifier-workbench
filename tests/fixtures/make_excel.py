"""Build Excel fixtures for the reader tests (M2-T02, E10).

openpyxl cannot store a formula's cached result, so ``with_cached_values`` patches the
sheet XML afterwards, which is what Excel itself writes on save.
"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import openpyxl


def save(wb: openpyxl.Workbook, path: Path, cached: dict[str, str] | None = None) -> Path:
    buf = io.BytesIO()
    wb.save(buf)
    data = buf.getvalue()
    if cached:
        data = with_cached_values(data, cached)
    path.write_bytes(data)
    return path


def with_cached_values(data: bytes, cached: dict[str, str]) -> bytes:
    """Fill ``<v />`` after each formula in ``cached`` (formula text -> cached value)."""
    src = zipfile.ZipFile(io.BytesIO(data))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            body = src.read(info.filename)
            if info.filename.startswith("xl/worksheets/"):
                for formula, value in cached.items():
                    pattern = re.escape(f"<f>{formula}</f><v />".encode())
                    body = re.sub(pattern, f"<f>{formula}</f><v>{value}</v>".encode(), body)
            dst.writestr(info, body)
    return out.getvalue()


def three_sheets(path: Path) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "events"
    ws.append(["x", "label"])
    ws.append([1.5, "yes"])
    ws.append([2.0, "no"])
    for name in ("notes", "meta"):
        other = wb.create_sheet(name)
        other.append(["k", "v"])
        other.append(["a", "1"])
    return save(wb, path)


def formulas(path: Path, *, cache: bool) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["a", "b", "label"])
    ws.append([3, "=A2*2", 1])
    ws.append([4, "=A3*2", 0])
    return save(wb, path, {"A2*2": "6", "A3*2": "8"} if cache else None)


def merged_header(path: Path) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["speed", None, "label"])
    ws.merge_cells("A1:B1")
    ws.append([1.0, 2.0, 1])
    ws.append([3.0, 4.0, 0])
    return save(wb, path)
