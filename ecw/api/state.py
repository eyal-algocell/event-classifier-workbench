"""Session state (spec §10.4): an undoable ``config`` plus an append-only ``log``.

Every committed change pushes the previous config (as canonical JSON) on the undo stack
and clears redo. Test evaluations, split versions and acknowledged warnings live in the
log, which undo never touches (N27). Each write carries the client's ``revision``; a
stale one is refused so two tabs cannot overwrite each other. Derived results are cached
by a hash of the config they depend on and are never stored in ``config``.
"""

from __future__ import annotations

import copy
import hashlib
import json
import threading
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

DEFAULT_CONFIG: dict[str, Any] = {
    "mapping": None,
    "handling": {},
    "split": {"config": None, "active_version": None},
    "features": {},
    "target_fpr": None,
    "deployment_prevalence": None,
    "models": [],
    "ui_mode": "guided",
    "seed": 20261120,
}
# Viewer preferences: kept in config (saved with the session) but outside undo/redo,
# so switching mode never changes or discards analysis state (spec §2, REQ-2-01).
PREFERENCES = ("ui_mode",)
LOG_KINDS = ("test_evaluations", "split_versions", "acknowledged_warnings")
CACHE_SIZE = 256


class StaleRevision(Exception):
    status = 409
    code = "stale_revision"
    action = "Reload the page to see the latest state of this session."

    def __init__(self) -> None:
        super().__init__("Session changed elsewhere. Reload to continue.")


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


class SessionState:
    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self._config: dict[str, Any] = copy.deepcopy(config or DEFAULT_CONFIG)
        self._log: dict[str, list[Any]] = {k: [] for k in LOG_KINDS}
        self._undo: list[str] = []
        self._redo: list[str] = []
        self.revision = 0
        self._cache: OrderedDict[str, Any] = OrderedDict()
        # FastAPI runs sync routes in a thread pool: check-and-change must be atomic
        self._lock = threading.RLock()

    # -- reading -------------------------------------------------------------------
    @property
    def config(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._config)

    @property
    def log(self) -> dict[str, list[Any]]:
        with self._lock:
            return copy.deepcopy(self._log)

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    # -- writing -------------------------------------------------------------------
    def _check(self, revision: int) -> None:
        if revision != self.revision:
            raise StaleRevision()

    def commit(self, changes: dict[str, Any], *, revision: int) -> int:
        """Apply top-level config ``changes`` as one undoable step."""
        with self._lock:
            return self._commit(changes, revision)

    def _commit(self, changes: dict[str, Any], revision: int) -> int:
        self._check(revision)
        unknown = set(changes) - set(DEFAULT_CONFIG)
        if unknown:
            raise KeyError(f"unknown config keys: {sorted(unknown)}")
        new = {**self._config, **copy.deepcopy(changes)}
        canonical(new)  # must be JSON-safe before anything changes
        self._undo.append(canonical(self._config))
        self._redo.clear()
        self._config = new
        self.revision += 1
        return self.revision

    def set_preference(self, key: str, value: Any) -> None:
        """Change a viewer preference: no undo step, redo kept, revision unchanged."""
        if key not in PREFERENCES:
            raise KeyError(f"not a preference: {key!r}")
        with self._lock:
            self._config[key] = copy.deepcopy(value)

    def _restore(self, snapshot: str) -> dict[str, Any]:
        restored: dict[str, Any] = json.loads(snapshot)
        for key in PREFERENCES:
            restored[key] = self._config[key]
        return restored

    def undo(self, *, revision: int) -> int:
        with self._lock:
            return self._undo_step(revision)

    def _undo_step(self, revision: int) -> int:
        self._check(revision)
        if not self._undo:
            raise LookupError("nothing to undo")
        self._redo.append(canonical(self._config))
        self._config = self._restore(self._undo.pop())
        self.revision += 1
        return self.revision

    def redo(self, *, revision: int) -> int:
        with self._lock:
            return self._redo_step(revision)

    def _redo_step(self, revision: int) -> int:
        self._check(revision)
        if not self._redo:
            raise LookupError("nothing to redo")
        self._undo.append(canonical(self._config))
        self._config = self._restore(self._redo.pop())
        self.revision += 1
        return self.revision

    def append_log(self, kind: str, entry: Any, *, revision: int) -> int:
        with self._lock:
            return self._append(kind, entry, revision)

    def _append(self, kind: str, entry: Any, revision: int) -> int:
        self._check(revision)
        if kind not in LOG_KINDS:
            raise KeyError(f"unknown log kind {kind!r}")
        self._log[kind].append(json.loads(canonical(entry)))
        self.revision += 1
        return self.revision

    # -- derived results -----------------------------------------------------------
    @staticmethod
    def _hash(name: str, key: dict[str, Any]) -> str:
        return hashlib.sha256(f"{name}\x00{canonical(key)}".encode()).hexdigest()

    def peek(self, name: str, key: dict[str, Any]) -> Any:
        """A cached result, or None; never computes."""
        with self._lock:
            return self._cache.get(self._hash(name, key))

    def cached(self, name: str, key: dict[str, Any], compute: Callable[[], Any]) -> Any:
        h = self._hash(name, key)
        with self._lock:
            if h in self._cache:
                self._cache.move_to_end(h)
                return self._cache[h]
        value = compute()  # outside the lock: a duplicate computation is harmless
        with self._lock:
            self._cache[h] = value
            if len(self._cache) > CACHE_SIZE:
                self._cache.popitem(last=False)
        return value

    # -- persistence ---------------------------------------------------------------
    def to_json(self) -> dict[str, Any]:
        return {
            "config": self.config,
            "log": self.log,
            "undo": list(self._undo),
            "redo": list(self._redo),
            "revision": self.revision,
        }

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> SessionState:
        s = cls({**copy.deepcopy(DEFAULT_CONFIG), **d.get("config", {})})
        for k in LOG_KINDS:
            s._log[k] = list(d.get("log", {}).get(k, []))
        s._undo = list(d.get("undo", []))
        s._redo = list(d.get("redo", []))
        s.revision = int(d.get("revision", 0))
        return s
