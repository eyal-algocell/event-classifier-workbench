"""The active session: its stored document, undoable state, and the data derived from
the uploaded file (read once, then cached by the config it depends on)."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ecw.api.errors import ApiError, NoSession
from ecw.api.session import SessionStore
from ecw.api.state import DEFAULT_CONFIG, SessionState
from ecw.core.dataset import Dataset, HandlingChoices, prepare
from ecw.core.io import Limits, RawTable, SheetChoiceRequired, TableReadError, read_table
from ecw.core.mapping import ColumnMapping, Role, infer_mapping
from ecw.core.split import SplitConfig, SplitResult, split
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
    sandbox: bool = False  # a tutorial session, stored under <ECW_HOME>/sandbox
    _report: tuple[str, ValidationReport] | None = field(default=None, repr=False)

    def mapping(self) -> ColumnMapping | None:
        m = self.state.config["mapping"]
        if not m:
            return None
        mapping = ColumnMapping.from_json(json.dumps(m))
        if self.table is None:
            return mapping
        # stored JSON has sorted keys; features keep the file's column order
        roles = {c: mapping.roles[c] for c in self.table.columns if c in mapping.roles}
        return replace(mapping, roles=roles)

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

    def groups(self, ds: Dataset) -> NDArray[np.int64] | None:
        """Group ids per dataset row from the mapped group column, or None."""
        m = self.mapping()
        if m is None or self.table is None:
            return None
        cols = m.columns_with(Role.GROUP)
        if not cols:
            return None
        pos = {int(r): i for i, r in enumerate(self.table.row_ids)}
        values = self.table.frame[cols[0]].to_numpy()[[pos[int(r)] for r in ds.row_ids]]
        _, codes = np.unique(values.astype(str), return_inverse=True)
        return np.asarray(codes, dtype=np.int64)

    def run_split(self, ds: Dataset, config: SplitConfig) -> SplitResult:
        key = {**self.data_key(), "split": config.to_json()}
        out: SplitResult = self.state.cached(
            "split", key, lambda: split(config, ds.y, groups=self.groups(ds))
        )
        return out

    def split_versions(self) -> list[dict[str, Any]]:
        """Versions as recorded in the append-only log: a confirm that replaced the
        previous version (no test evaluation on it) supersedes that entry."""
        versions: list[dict[str, Any]] = []
        for e in self.state.log["split_versions"]:
            if e.get("replaces") is not None:
                versions = [v for v in versions if v["number"] != e["replaces"]]
            versions.append({"number": e["number"], "config": e["config"]})
        return versions

    def split_config(self, number: int) -> dict[str, Any]:
        """Config of any version ever confirmed (replaced ones stay resolvable for undo)."""
        for e in self.state.log["split_versions"]:
            if e["number"] == number:
                cfg: dict[str, Any] = e["config"]
                return cfg
        raise LookupError(f"there is no split version {number}")

    def split_result(self, ds: Dataset) -> SplitResult | None:
        """The active confirmed split for the current dataset, or None."""
        number = self.state.config["split"]["active_version"]
        if number is None:
            return None
        return self.run_split(ds, SplitConfig.from_json(self.split_config(number)))

    def analysis_key(self) -> dict[str, Any]:
        """Cache key for results computed on a part's rows: the data, the active split
        and the seed (a re-split, undo or seed change must never serve stale rows)."""
        cfg = self.state.config
        number = cfg["split"]["active_version"]
        split = None if number is None else self.split_config(number)
        return {**self.data_key(), "split": split, "seed": cfg["seed"]}

    def train_dataset(self, ds: Dataset) -> tuple[Dataset, str]:
        """Train rows as a Dataset (medians from Train), or all rows without a split."""
        res = self.split_result(ds)
        if res is None:
            return ds, "all data"
        tr = res.mask(0)
        X = ds.X[tr]
        medians = {
            f: float(np.nanmedian(X[:, j])) if (~np.isnan(X[:, j])).any() else float("nan")
            for j, f in enumerate(ds.features)
        }
        return replace(ds, X=X, y=ds.y[tr], row_ids=ds.row_ids[tr], medians=medians), "Train"

    def dataset(self) -> Dataset:
        """The prepared dataset for the current mapping and handling choices."""
        m = self.mapping()
        if self.table is None or m is None:
            raise NoSession()
        if not self.analysis_allowed():
            raise ApiError(
                409,
                "analysis_blocked",
                "This dataset cannot be analysed until the errors on the Load screen are fixed.",
                "Open Load and map, fix the listed errors (for example the label column), "
                "then come back.",
            )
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
        # tutorials run in sessions of their own, never listed with the user's (§13.1)
        self.sandbox_store = SessionStore(
            store.home, clock=store.clock, folder="sandbox", id_prefix="sbx-"
        )
        self.limits = limits
        self.active: Active | None = None
        self.dirty = False
        self.save_error: dict[str, str] | None = None
        # while a tutorial runs, a dataset loaded on the Load screen becomes a sandbox
        # session too; the tutorial routes record it as the run's session
        self.in_tutorial = False
        self.on_sandbox_open: Callable[[Active], None] | None = None

    def store_for(self, a: Active) -> SessionStore:
        return self.sandbox_store if a.sandbox else self.store

    @property
    def new_session_store(self) -> SessionStore:
        """Where a newly loaded dataset is stored: the sandbox during a tutorial."""
        return self.sandbox_store if self.in_tutorial else self.store

    def require(self) -> Active:
        if self.active is None:
            raise NoSession()
        return self.active

    def persist(self, a: Active) -> None:
        """Write the session; on failure keep the change in memory and report it."""
        a.doc = {**a.doc, **a.state.to_json()}
        try:
            self.store_for(a).save(a.id, a.doc)
        except OSError as e:
            self.dirty = True
            self.save_error = {
                "code": "save_failed",
                "message": f"The change is kept but could not be saved: {e.strerror or e}.",
                "action": (
                    f"Check that {self.store_for(a).root} is writable and has free space; "
                    "ECW retries every 30 seconds."
                ),
            }
            return
        self.dirty = False
        self.save_error = None

    def open_existing(self, sid: str, *, sandbox: bool = False) -> Active:
        store = self.sandbox_store if sandbox else self.store
        doc = store.load(sid)
        a = Active(sid, doc, SessionState.from_json(doc), sandbox=sandbox)
        self.read(a, sheet=doc["dataset"].get("sheet"), reset=False)
        self.active = a
        return a

    def open_new(self, sid: str) -> Active:
        """Open a session just created in ``new_session_store``."""
        sandbox = self.in_tutorial
        doc = (self.sandbox_store if sandbox else self.store).load(sid)
        a = Active(sid, doc, SessionState(), sandbox=sandbox)
        self.active = a
        self.read(a, sheet=None)
        if sandbox and self.on_sandbox_open is not None:
            self.on_sandbox_open(a)
        return a

    def read(self, a: Active, sheet: str | None, *, reset: bool = True) -> None:
        """Read the stored upload; on success infer the mapping as the initial config."""
        a.table, a.read_error, a.sheets = None, None, None
        try:
            path = self.store_for(a).input_path(a.id)
            a.table = read_table(path, sheet=sheet, limits=self.limits)
        except SheetChoiceRequired as e:
            a.sheets = list(e.sheets)
        except TableReadError as e:
            a.read_error = e
        if not reset:
            return
        if a.table is not None:
            mapping = json.loads(infer_mapping(a.table).to_json())
            a.state = SessionState({**DEFAULT_CONFIG, "mapping": mapping})
            a.doc["dataset"] = {**a.doc["dataset"], "rows": a.table.n_rows, "sheet": sheet}
        self.persist(a)
