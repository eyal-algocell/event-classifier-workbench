"""The generated formatting vectors (frontend oracle) must match the Python formatter."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VECTORS = ROOT / "tests" / "fixtures" / "format_vectors_generated.json"


def test_generated_vectors_are_fresh(tmp_path: Path) -> None:
    before = VECTORS.read_bytes()
    try:
        subprocess.run(
            [sys.executable, "scripts/gen_format_vectors.py"],
            cwd=ROOT,
            check=True,
            capture_output=True,
        )
        assert VECTORS.read_bytes() == before, "run scripts/gen_format_vectors.py and commit"
    finally:
        VECTORS.write_bytes(before)
