"""Local mirror of every CI level (M0-T02, M0-T03, M0-T07). CI calls only these sessions."""

from __future__ import annotations

import nox

nox.options.default_venv_backend = "none"  # run inside the uv-managed .venv
nox.options.sessions = ["lint", "types", "fast"]


@nox.session
def lint(session: nox.Session) -> None:
    session.run("ruff", "check", ".")
    session.run("ruff", "format", "--check", ".")


@nox.session
def types(session: nox.Session) -> None:
    session.run("mypy")


FAST_MARKERS = "not slow and not statistical and not perf and not e2e"
FAST_PATHS = ["tests/unit", "tests/property", "tests/reference", "tests/api", "tests/security"]


@nox.session
def fast(session: nox.Session) -> None:
    """Unit + property + reference + api (+ quick security checks); engine coverage gate."""
    paths = [p for p in FAST_PATHS if __import__("pathlib").Path(p).is_dir()]
    session.run(
        "pytest",
        *paths,
        "-m",
        FAST_MARKERS,
        "--cov",
        "--cov-branch",
        "--cov-report=json:coverage.json",
        "--cov-report=term:skip-covered",
        "-q",
    )
    session.run("python", "-m", "scripts.coverage_gate", "coverage.json")
