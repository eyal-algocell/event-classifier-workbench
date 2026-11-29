"""M12-T08: versioning and migration (REQ-15-16).

A session saved by an earlier build (tests/fixtures/sessions/v<schema>/, written by
scripts/make_session_fixture.py) opens in this build with the same results; every schema
step has a migration and every schema version a fixture; the version numbers agree.
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import math
import shutil
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import ecw
from ecw.api.migrations import CURRENT_SCHEMA, MIGRATIONS, migrate

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "sessions"


def _same(a: Any, b: Any, path: str = "") -> list[str]:
    """Equal, with floats within 1e-9 (relative, or absolute near zero: REQ-15-11)."""
    if isinstance(a, float) or isinstance(b, float):
        if isinstance(a, int | float) and isinstance(b, int | float):
            if math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12):
                return []
        return [f"{path}: {a!r} != {b!r}"]
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a) != set(b):
            return [f"{path}: keys {sorted(set(a) ^ set(b))}"]
        return [m for k in a for m in _same(a[k], b[k], f"{path}.{k}")]
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: length {len(a)} != {len(b)}"]
        return [
            m
            for i, (x, y) in enumerate(zip(a, b, strict=True))
            for m in _same(x, y, f"{path}[{i}]")
        ]
    return [] if a == b else [f"{path}: {a!r} != {b!r}"]


def _results(c: TestClient) -> dict[str, Any]:
    spec = importlib.util.spec_from_file_location(
        "make_session_fixture", ROOT / "scripts" / "make_session_fixture.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out: dict[str, Any] = mod.results(c)
    return out


@pytest.mark.parametrize("version", range(1, CURRENT_SCHEMA + 1))
def test_saved_session_gives_the_same_results(client: TestClient, home: Path, version: int) -> None:
    src = FIXTURES / f"v{version}"
    expected = json.loads((src / "expected.json").read_text(encoding="utf-8"))
    sid = expected["session_id"]
    shutil.copytree(src / sid, home / "sessions" / sid)
    r = client.post(f"/api/sessions/{sid}/open")
    assert r.status_code == 200, r.text
    diffs = _same(_results(client), expected["results"])
    assert not diffs, diffs[:10]


def test_every_schema_step_has_a_migration_and_a_fixture() -> None:
    """Bumping CURRENT_SCHEMA without a migration and a fixture fails here."""
    assert set(MIGRATIONS) == set(range(CURRENT_SCHEMA))
    for v in range(1, CURRENT_SCHEMA + 1):
        assert (FIXTURES / f"v{v}" / "expected.json").is_file(), f"no fixture for schema v{v}"


def test_the_chain_reaches_the_current_schema() -> None:
    doc, changed = migrate({"id": "abc", "schema_version": 0, "dataset_name": "x"})
    assert changed and doc["schema_version"] == CURRENT_SCHEMA


def test_version_numbers_agree(client: TestClient) -> None:
    """ecw.__version__, the installed package (pyproject reads it) and the report's
    reproducibility section say the same version."""
    from tests.api.helpers import load_synthetic

    assert importlib.metadata.version("ecw") == ecw.__version__
    load_synthetic(client, "D02")
    client.post("/api/threshold", json={"feature": "f_d30", "criterion": "youden", "commit": True,
                                        "revision": 0})  # fmt: skip
    r = client.post("/api/report", json={"format": "json"})
    assert r.status_code == 200, r.text
    report = json.loads(r.text)
    assert report["versions"]["ecw"] == ecw.__version__  # the reproducibility section
    assert report["report"]["ecw_version"] == ecw.__version__
    saved = client.post("/api/session/save").json()["path"]
    assert json.loads(Path(saved).read_text(encoding="utf-8"))["app_version"] == ecw.__version__
