"""M0-T03: test harness, markers, Hypothesis profiles, coverage gate (REQ-14.1-01, REQ-14.1-02)."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest
from hypothesis import settings

from scripts.coverage_gate import check_totals

ROOT = Path(__file__).resolve().parents[2]


def _pytest_ini() -> dict[str, object]:
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    ini: dict[str, object] = meta["tool"]["pytest"]["ini_options"]
    return ini


def test_markers_registered() -> None:
    ini = _pytest_ini()
    names = {str(m).split(":")[0].strip() for m in ini["markers"]}  # type: ignore[attr-defined]
    assert {"slow", "statistical", "perf", "e2e", "security"} <= names
    assert "--strict-markers" in str(ini["addopts"])


def test_hypothesis_profiles() -> None:
    assert settings.get_profile("ci").max_examples == 200
    assert settings.get_profile("nightly").max_examples == 5000


def _totals(lines: int, covered: int, branches: int, cov_br: int) -> dict[str, object]:
    return {
        "totals": {
            "num_statements": lines,
            "covered_lines": covered,
            "num_branches": branches,
            "covered_branches": cov_br,
        }
    }


@pytest.mark.parametrize(
    ("data", "ok"),
    [
        (_totals(100, 90, 100, 80), True),
        (_totals(100, 89, 100, 100), False),  # line 89% < 90
        (_totals(100, 100, 100, 79), False),  # branch 79% < 80
        (_totals(0, 0, 0, 0), True),  # empty package
    ],
)
def test_coverage_gate_checks_line_and_branch_separately(
    data: dict[str, object], ok: bool, tmp_path: Path
) -> None:
    f = tmp_path / "cov.json"
    f.write_text(json.dumps(data), encoding="utf-8")
    passed, message = check_totals(f, line_min=90.0, branch_min=80.0)
    assert passed is ok
    assert "line" in message and "branch" in message


def test_coverage_gate_accepts_report_without_branch_keys(tmp_path: Path) -> None:
    # coverage.py omits branch totals when no measured file has a branch.
    f = tmp_path / "cov.json"
    f.write_text(json.dumps({"totals": {"num_statements": 0, "covered_lines": 0}}), "utf-8")
    passed, _ = check_totals(f, line_min=90.0, branch_min=80.0)
    assert passed


def test_coverage_gate_fails_when_nothing_was_measured(tmp_path: Path) -> None:
    # A misconfigured `source` measures nothing; the gate must not read that as 100%.
    src = tmp_path / "core"
    src.mkdir()
    (src / "roc.py").write_text("def auc() -> float:\n    return 0.5\n", encoding="utf-8")
    f = tmp_path / "cov.json"
    f.write_text(json.dumps({"totals": {"num_statements": 0, "covered_lines": 0}}), "utf-8")
    passed, message = check_totals(f, line_min=90.0, branch_min=80.0, source_dir=src)
    assert not passed
    assert "nothing measured" in message


def test_coverage_gate_accepts_empty_source(tmp_path: Path) -> None:
    src = tmp_path / "core"
    src.mkdir()
    (src / "__init__.py").write_text('"""Docstring only."""\n', encoding="utf-8")
    f = tmp_path / "cov.json"
    f.write_text(json.dumps({"totals": {"num_statements": 0, "covered_lines": 0}}), "utf-8")
    assert check_totals(f, line_min=90.0, branch_min=80.0, source_dir=src)[0]
