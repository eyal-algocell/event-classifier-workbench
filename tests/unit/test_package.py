"""M0-T01: package skeleton (REQ-3-03, REQ-15-16)."""

import re
import subprocess
import sys
import tomllib
from pathlib import Path

import ecw

ROOT = Path(__file__).resolve().parents[2]


def test_version_is_semver() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", ecw.__version__)


def test_cli_version() -> None:
    out = subprocess.run(
        [sys.executable, "-m", "ecw", "--version"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert out.stdout.strip() == f"ecw {ecw.__version__}"


def test_requires_python_311() -> None:
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert meta["project"]["requires-python"] == ">=3.11"
    assert meta["project"]["scripts"]["ecw"] == "ecw.cli:main"


def test_subpackages_exist() -> None:
    for sub in ("core", "synth", "api", "report"):
        assert (ROOT / "ecw" / sub / "__init__.py").is_file(), sub
