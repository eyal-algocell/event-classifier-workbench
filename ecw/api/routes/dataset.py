"""Dataset upload, sheet choice, synthetic datasets and column mapping (spec §4)."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import replace
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from ecw.api.errors import ApiError
from ecw.api.jsonable import jsonable
from ecw.api.workspace import Active, Workspace
from ecw.core.dataset import HandlingChoices, handling_summary
from ecw.core.mapping import ColumnMapping, Role

router = APIRouter(prefix="/api")
PREVIEW_ROWS = 50
CHUNK = 1 << 20


def _ws(request: Request) -> Workspace:
    ws: Workspace = request.app.state.workspace
    return ws


def _mb(n: float) -> str:
    return f"{n / 2**20:,.0f} MB"


def dataset_response(a: Active) -> dict[str, Any]:
    out: dict[str, Any] = {
        "session_id": a.id,
        "revision": a.state.revision,
        "dataset": {
            "name": a.doc["dataset"]["name"],
            "original_name": a.doc["dataset"]["original_name"],
            "rows": a.doc["dataset"].get("rows"),
            "columns": list(a.table.columns) if a.table is not None else [],
        },
        "needs_sheet": a.sheets is not None,
    }
    if a.sheets is not None:
        out["sheets"] = a.sheets
        return out
    if a.table is not None:
        head = a.table.frame.head(PREVIEW_ROWS)
        out["preview"] = {
            "columns": ["row_id", *a.table.columns],
            "rows": [
                [int(rid), *(str(v) for v in row)]
                for rid, row in zip(
                    a.table.row_ids[:PREVIEW_ROWS], head.itertuples(index=False), strict=True
                )
            ],
        }
        out["mapping"] = a.state.config["mapping"]
    else:
        out["preview"] = {"columns": [], "rows": []}
        out["mapping"] = None
    out["findings"] = jsonable(a.findings())
    out["analysis_allowed"] = a.analysis_allowed()
    out["label_counts"] = {}
    out["handling"] = a.state.config["handling"]
    out["handling_summary"] = []
    m = a.mapping()
    if a.table is not None and m is not None and m.label is not None:
        cells = a.table.frame[m.label].astype(str).str.strip().str.casefold()
        counts = cells[cells != ""].value_counts()
        out["label_counts"] = {str(k): int(v) for k, v in counts.items()}
        try:
            choices = HandlingChoices.from_dict(a.state.config["handling"])
            out["handling_summary"] = jsonable(handling_summary(a.table, m, choices))
        except (KeyError, ValueError):
            out["handling_summary"] = []
    return out


def _too_big(limit: int, size: int | None) -> ApiError:
    what = f"The file is {_mb(size)}" if size else "The file is too large"
    return ApiError(
        413,
        "file_too_large",
        f"{what}; the limit is {_mb(limit)}.",
        "Split the file, or keep only the label and feature columns, and load it again.",
    )


@router.post("/dataset")
async def upload(request: Request, name: str) -> dict[str, Any]:
    ws = _ws(request)
    ctype = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if ctype != "application/octet-stream":  # not CORS-safelisted: no cross-site simple POST
        raise ApiError(
            415,
            "unsupported_media_type",
            "Send the file as application/octet-stream.",
            "Use the Load screen to upload the file.",
        )
    # a file from the user's disk is theirs: it never goes into a walkthrough's sandbox
    ws.in_tutorial = False
    limit = ws.limits.max_bytes
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise _too_big(limit, int(declared))
    ws.new_session_store.incoming.mkdir(parents=True, exist_ok=True)
    tmp = ws.new_session_store.incoming / f"upload-{os.getpid()}-{id(request)}.part"
    digest, size = hashlib.sha256(), 0
    try:
        with open(tmp, "wb") as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > limit:
                    raise _too_big(limit, None)
                digest.update(chunk)
                f.write(chunk)
        ref = await run_in_threadpool(
            ws.new_session_store.create_from_file, name, tmp, digest.hexdigest()
        )
    finally:
        if tmp.exists():
            tmp.unlink()
    # reading and validating a large table must not block other requests
    a = await run_in_threadpool(ws.open_new, ref.id)
    return await run_in_threadpool(dataset_response, a)


class SheetBody(BaseModel):
    sheet: str


@router.post("/dataset/sheet")
def choose_sheet(body: SheetBody, request: Request) -> dict[str, Any]:
    ws = _ws(request)
    a = ws.require()
    if a.sheets is None:  # only right after an upload that asked for a sheet
        raise ApiError(
            409,
            "no_sheet_choice",
            "This dataset is not waiting for a sheet choice.",
            "Load a workbook to choose one of its sheets.",
        )
    if body.sheet not in a.sheets:
        raise ApiError(
            422,
            "unknown_sheet",
            f"The workbook has no sheet {body.sheet!r}.",
            f"Choose one of: {', '.join(a.sheets)}.",
        )
    ws.read(a, sheet=body.sheet)
    return dataset_response(a)


class SyntheticBody(BaseModel):
    id: str


@router.post("/dataset/synthetic")
def synthetic(body: SyntheticBody, request: Request) -> dict[str, Any]:
    from ecw.synth import registered_ids

    ids = list(registered_ids())
    if body.id not in ids:
        raise ApiError(
            404,
            "unknown_dataset",
            f"There is no synthetic dataset {body.id!r}.",
            f"Choose one of: {', '.join(ids)}.",
        )
    return dataset_response(open_synthetic(_ws(request), body.id))


def open_synthetic(ws: Workspace, dataset_id: str) -> Active:
    """A new session (a sandbox one during a tutorial) holding a synthetic dataset."""
    from ecw.synth import DEFAULT_SEED, generate
    from ecw.synth.export import csv_bytes

    ds = generate(dataset_id, seed=DEFAULT_SEED)
    data = csv_bytes(ds)
    ref = ws.new_session_store.create(f"{dataset_id}.csv", data, dataset_name=dataset_id)
    return ws.open_new(ref.id)


class MappingBody(BaseModel):
    revision: int
    mapping: dict[str, Any]


@router.put("/mapping")
def put_mapping(body: MappingBody, request: Request) -> dict[str, Any]:
    ws = _ws(request)
    a = ws.require()
    if a.table is None:
        raise ApiError(
            409, "no_table", "The file could not be read as a table.", "Load a different file."
        )
    try:
        m = ColumnMapping.from_json(json.dumps(body.mapping))
    except (KeyError, TypeError, ValueError) as e:
        raise ApiError(
            422,
            "invalid_mapping",
            f"The mapping is incomplete: {e}.",
            "Send every column with a role, plus label and positive value.",
        ) from e
    unknown = set(m.roles) - set(a.table.columns)
    missing = set(a.table.columns) - set(m.roles)
    if unknown or missing:
        names = ", ".join(sorted(unknown or missing))
        what = "unknown" if unknown else "missing"
        raise ApiError(
            422,
            "invalid_mapping",
            f"The mapping has {what} columns: {names}.",
            "Give a role to exactly the columns in the file.",
        )
    if m.label is not None and m.roles.get(m.label) != "label":
        raise ApiError(
            422,
            "invalid_mapping",
            f"'{m.label}' is the label but its role is {m.roles.get(m.label)}.",
            "Set the label column's role to label.",
        )
    current = a.mapping()
    if m.label is not None and (current is None or m.label != current.label):
        # a new label column: infer its two values and the positive one, as on load
        values = set(a.table.frame[m.label].astype(str).str.strip())
        values.discard("")
        roles, label = dict(m.roles), m.label
        m = m.with_label(label, values if len(values) <= 50 else None)
        m = replace(m, roles={**roles, label: Role.LABEL})
    a.state.commit({"mapping": json.loads(m.to_json())}, revision=body.revision)
    ws.persist(a)
    return dataset_response(a)


@router.get("/dataset")
def get_dataset(request: Request) -> dict[str, Any]:
    """The active dataset: preview, mapping and findings (used after a page reload)."""
    return dataset_response(_ws(request).require())


class HandlingBody(BaseModel):
    revision: int
    handling: dict[str, Any]


@router.put("/handling")
def put_handling(body: HandlingBody, request: Request) -> dict[str, Any]:
    """V5–V8 handling choices (spec §4); undoable like a mapping change."""
    ws = _ws(request)
    a = ws.require()
    try:
        choices = HandlingChoices.from_dict(body.handling)
    except (ValueError, TypeError, AttributeError) as e:
        raise ApiError(
            422,
            "invalid_handling",
            f"Invalid handling choice: {e}.",
            "Use exclude, impute_median or drop_row for missing values and "
            "missing or clip for infinite values.",
        ) from e
    a.state.commit({"handling": choices.to_dict()}, revision=body.revision)
    ws.persist(a)
    return dataset_response(a)
