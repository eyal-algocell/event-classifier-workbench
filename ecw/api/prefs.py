"""Preferences kept across sessions in ``<ECW_HOME>/prefs.json`` (M11-T03).

What the walkthrough needs to survive a restart (spec §13.1): whether the first-launch
offer was answered, which tutorials are complete, and where a tutorial run stopped.
A damaged file is treated as empty rather than blocking the app.
"""

from __future__ import annotations

import copy
import json
import threading
from pathlib import Path
from typing import Any

from ecw.api.session import atomic_write

DEFAULTS: dict[str, Any] = {
    "first_launch_done": False,
    "completed": [],
    # {id, step, mode, session_id} while a tutorial is under way
    "progress": None,
    # the user's own session to return to when a tutorial is paused or finished
    "return_to": None,
}


class Prefs:
    def __init__(self, home: Path) -> None:
        self.path = home / "prefs.json"
        self._lock = threading.RLock()

    def load(self) -> dict[str, Any]:
        with self._lock:
            try:
                stored = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                stored = {}
            if not isinstance(stored, dict):
                stored = {}
            return {**copy.deepcopy(DEFAULTS), **{k: stored[k] for k in DEFAULTS if k in stored}}

    def modify(self, change: Any) -> dict[str, Any]:
        """Apply ``change(prefs) -> dict of changes`` atomically (read and write under one
        lock: sync routes run in a thread pool)."""
        with self._lock:
            return self.update(**change(self.load()))

    def update(self, **changes: Any) -> dict[str, Any]:
        unknown = set(changes) - set(DEFAULTS)
        if unknown:
            raise KeyError(f"unknown preferences: {sorted(unknown)}")
        with self._lock:
            prefs = {**self.load(), **copy.deepcopy(changes)}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(self.path, json.dumps(prefs, indent=1, sort_keys=True).encode("utf-8"))
            return prefs
