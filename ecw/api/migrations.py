"""Session-file migrations (spec §15): each step upgrades one schema version."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

CURRENT_SCHEMA = 1


def _v0_to_v1(d: dict[str, Any]) -> dict[str, Any]:
    """v0 kept dataset facts and the mapping at the top level."""
    return {
        "schema_version": 1,
        "app_version": d.get("app_version", "0.0.0"),
        "id": d["id"],
        "created": d.get("created"),
        "updated": d.get("updated", d.get("created")),
        "dataset": {
            "name": d.get("dataset_name"),
            "original_name": d.get("original_name"),
            "sha256": d.get("sha256"),
            "rows": d.get("rows"),
        },
        "config": {"mapping": d.get("mapping")} if d.get("mapping") is not None else {},
        "log": {},
    }


MIGRATIONS: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {0: _v0_to_v1}


def migrate(d: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Run the chain up to CURRENT_SCHEMA; returns (document, changed)."""
    changed = False
    while int(d.get("schema_version", 0)) < CURRENT_SCHEMA:
        d = MIGRATIONS[int(d.get("schema_version", 0))](d)
        changed = True
    return d, changed
