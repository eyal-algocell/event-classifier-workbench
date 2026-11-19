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
