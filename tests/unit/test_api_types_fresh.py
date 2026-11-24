"""frontend/src/api/types.gen.ts must match the current FastAPI schema (M9-T02)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_generated_types_are_fresh() -> None:
    spec = importlib.util.spec_from_file_location("gen", ROOT / "scripts" / "gen_api_types.py")
    assert spec and spec.loader
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    current = (ROOT / "frontend" / "src" / "api" / "types.gen.ts").read_text(encoding="utf-8")
    assert current == gen.generate(), "run: uv run python scripts/gen_api_types.py"
