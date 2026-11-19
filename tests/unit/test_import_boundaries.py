"""M0-T04: import boundaries (REQ-3-04, REQ-15-14).

ecw.core must stay usable from notebooks and CI with no web stack, and ecw.synth
must compute ground truth without the engine it is used to validate.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

CORE_FORBIDDEN = ("fastapi", "starlette", "uvicorn", "jinja2", "ecw.api", "ecw.report")
SYNTH_FORBIDDEN = ("ecw.core",)


def imported_modules(source: str) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module)
    return found


def violations(package: str, forbidden: tuple[str, ...]) -> list[str]:
    bad: list[str] = []
    for path in sorted((ROOT / "ecw" / package).rglob("*.py")):
        for mod in imported_modules(path.read_text(encoding="utf-8")):
            if any(mod == f or mod.startswith(f + ".") for f in forbidden):
                bad.append(f"{path.relative_to(ROOT)} imports {mod}")
    return bad


def test_core_has_no_web_imports() -> None:
    assert violations("core", CORE_FORBIDDEN) == []


def test_synth_does_not_import_core() -> None:
    assert violations("synth", SYNTH_FORBIDDEN) == []


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("import fastapi", {"fastapi"}),
        ("from ecw.core.roc import auc", {"ecw.core.roc"}),
        ("import os, starlette.requests", {"os", "starlette.requests"}),
        ("from . import sibling", set()),
    ],
)
def test_detector_finds_imports(source: str, expected: set[str]) -> None:
    assert imported_modules(source) == expected


def test_detector_flags_a_planted_violation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pkg = tmp_path / "ecw" / "core"
    pkg.mkdir(parents=True)
    (pkg / "bad.py").write_text("from fastapi import FastAPI\n", encoding="utf-8")
    monkeypatch.setattr(sys.modules[__name__], "ROOT", tmp_path)
    assert violations("core", CORE_FORBIDDEN) == [str(Path("ecw/core/bad.py")) + " imports fastapi"]
