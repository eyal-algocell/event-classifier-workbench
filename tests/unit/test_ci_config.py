"""M0-T07: CI workflows run nox sessions mirroring each §14.1 level (REQ-14.1-01..10)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows"

REQUIRED = {
    "commit": {"lint", "types", "fast", "frontend"},
    "merge": {"lint", "types", "fast", "frontend", "e2e", "report", "security"},
    "nightly": {"statistical", "perf", "nightly"},
}


def load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load((WF / f"{name}.yml").read_text(encoding="utf-8"))
    return data


def nox_sessions_in(workflow: dict[str, Any]) -> set[str]:
    found: set[str] = set()
    for job in workflow["jobs"].values():
        for step in job.get("steps", []):
            run = step.get("run", "")
            for m in re.finditer(r"nox\s+-s\s+([\w\s-]+?)(?:$|\n|&&|;)", run):
                found.update(m.group(1).split())
    return found


def defined_sessions() -> set[str]:
    text = (ROOT / "noxfile.py").read_text(encoding="utf-8")
    return set(re.findall(r"@nox\.session[^\n]*\ndef (\w+)\(", text))


@pytest.mark.parametrize("name", sorted(REQUIRED))
def test_workflows_cover_every_level(name: str) -> None:
    assert REQUIRED[name] <= nox_sessions_in(load(name))


@pytest.mark.parametrize("name", sorted(REQUIRED))
def test_workflow_sessions_exist_in_noxfile(name: str) -> None:
    assert nox_sessions_in(load(name)) <= defined_sessions()


@pytest.mark.parametrize("name", sorted(REQUIRED))
def test_matrix_covers_linux_and_windows(name: str) -> None:
    for job in load(name)["jobs"].values():
        if "matrix" in job.get("strategy", {}):
            assert {"ubuntu-latest", "windows-latest"} <= set(job["strategy"]["matrix"]["os"])
            return
    pytest.fail(f"{name}.yml has no OS matrix")


def test_nightly_uses_nightly_hypothesis_profile() -> None:
    wf = load("nightly")
    env = {**wf.get("env", {})}
    for job in wf["jobs"].values():
        env.update(job.get("env", {}))
    assert env.get("HYPOTHESIS_PROFILE") == "nightly"


def test_triggers() -> None:
    # PyYAML reads the bare key `on` as boolean True.
    assert "push" in load("commit")[True]
    assert "pull_request" in load("merge")[True] or "push" in load("merge")[True]
    assert "schedule" in load("nightly")[True]


def _locked_packages() -> set[str]:
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    return set(re.findall(r'^name = "([^"]+)"', lock, re.MULTILINE))


@pytest.mark.parametrize("name", sorted(REQUIRED))
def test_workflow_tools_are_locked_dependencies(name: str) -> None:
    """Every `uv run <tool>` in a workflow must be installed by `uv sync --locked`."""
    locked = _locked_packages() | {"python"}
    for job in load(name)["jobs"].values():
        for step in job.get("steps", []):
            for tool in re.findall(r"uv run ([\w-]+)", step.get("run", "")):
                assert tool in locked, f"{name}.yml runs `{tool}`, which is not in uv.lock"
