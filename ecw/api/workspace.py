"""The active session: its stored document, undoable state, and the data derived from
the uploaded file (read once, then cached by the config it depends on)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from ecw.api.errors import NoSession
from ecw.api.session import SessionStore
from ecw.api.state import DEFAULT_CONFIG, SessionState
from ecw.core.dataset import Dataset, HandlingChoices, prepare
from ecw.core.io import Limits, RawTable, SheetChoiceRequired, TableReadError, read_table
from ecw.core.mapping import ColumnMapping, infer_mapping
from ecw.core.validate import (
    Finding,
    ValidationReport,
    detect_sentinels,
    finding_from_read_error,
    validate,
)


@dataclass
class Active:
    id: str
    doc: dict[str, Any]
    state: SessionState
    table: RawTable | None = None
    read_error: TableReadError | None = None
    sheets: list[str] | None = None
    _report: tuple[str, ValidationReport] | None = field(default=None, repr=False)

    def mapping(self) -> ColumnMapping | None:
        m = self.state.config["mapping"]
        return ColumnMapping.from_json(json.dumps(m)) if m else None

    def report(self) -> ValidationReport:
        if self.read_error is not None:
            return ValidationReport((finding_from_read_error(self.read_error),))
        m = self.mapping()
        assert self.table is not None and m is not None
        key = m.to_json()
        if self._report is None or self._report[0] != key:
            self._report = (key, validate(self.table, m))
        return self._report[1]

    def findings(self) -> list[Finding]:
        return list(self.report().findings)

    def analysis_allowed(self) -> bool:
        return self.table is not None and self.report().analysis_allowed

    def data_key(self) -> dict[str, Any]:
        """The config a dataset-derived result depends on (its cache key)."""
        cfg = self.state.config
        return {"mapping": cfg["mapping"], "handling": cfg["handling"]}

    def split_result(self, ds: Dataset) -> Any:
        """The active confirmed split for the current dataset, or None (set up in M8-T08)."""
        return None

    def dataset(self) -> Dataset:
        """The prepared dataset for the current mapping and handling choices."""
        m = self.mapping()
        if self.table is None or m is None or not self.analysis_allowed():
            raise NoSession()
        cfg = self.state.config
        table = self.table

        def build() -> Dataset:
            sentinels = detect_sentinels(table, m)
            return prepare(table, m, HandlingChoices.from_dict(cfg["handling"]), sentinels)

        key = {"mapping": cfg["mapping"], "handling": cfg["handling"]}
        result: Dataset = self.state.cached("dataset", key, build)
        return result


class Workspace:
    def __init__(self, store: SessionStore, limits: Limits) -> None:
        self.store = store
        self.limits = limits
        self.active: Active | None = None

    def require(self) -> Active:
        if self.active is None:
            raise NoSession()
        return self.active

    def persist(self, a: Active) -> None:
        a.doc = {**a.doc, **a.state.to_json()}
        self.store.save(a.id, a.doc)

    def open_new(self, sid: str) -> Active:
        doc = self.store.load(sid)
        a = Active(sid, doc, SessionState())
        self.active = a
        self.read(a, sheet=None)
        return a

    def read(self, a: Active, sheet: str | None) -> None:
        """Read the stored upload; on success infer the mapping as the initial config."""
        a.table, a.read_error, a.sheets = None, None, None
        try:
            a.table = read_table(self.store.input_path(a.id), sheet=sheet, limits=self.limits)
        except SheetChoiceRequired as e:
            a.sheets = list(e.sheets)
        except TableReadError as e:
            a.read_error = e
        if a.table is not None:
            mapping = json.loads(infer_mapping(a.table).to_json())
            a.state = SessionState({**DEFAULT_CONFIG, "mapping": mapping})
            a.doc["dataset"] = {**a.doc["dataset"], "rows": a.table.n_rows, "sheet": sheet}
        self.persist(a)
