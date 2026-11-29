"""Local mirror of every CI level (M0-T02, M0-T03, M0-T07). CI calls only these sessions."""

from __future__ import annotations

from pathlib import Path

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
    paths = [p for p in FAST_PATHS if Path(p).is_dir()]
    session.run(
        "pytest",
        *paths,
        "-m",
        FAST_MARKERS,
        "-n",
        "auto",
        "--cov",
        "--cov-branch",
        "--cov-report=json:coverage.json",
        "--cov-report=term:skip-covered",
        "-q",
    )
    session.run("python", "-m", "scripts.coverage_gate", "coverage.json")


def _run_suite(session: nox.Session, paths: list[str], *pytest_args: str) -> None:
    """Run pytest on the given test directories, skipping cleanly until they exist."""
    present = [p for p in paths if Path(p).is_dir()]
    if not present:
        session.skip(f"no tests yet in {', '.join(paths)}")
    session.run("pytest", *present, "-q", *pytest_args)


@nox.session
def frontend(session: nox.Session) -> None:
    """TypeScript strict lint, Vitest, production build into ecw/api/static (M0-T09)."""
    if not Path("frontend/package.json").is_file():
        session.skip("frontend not scaffolded yet")
    session.run("npm", "--prefix", "frontend", "ci", external=True)
    session.run("npm", "--prefix", "frontend", "run", "lint", external=True)
    session.run("npm", "--prefix", "frontend", "test", external=True)
    session.run("npm", "--prefix", "frontend", "run", "build", external=True)
    session.env["ECW_REQUIRE_STATIC"] = "1"
    session.run("pytest", "tests/security/test_static_assets.py", "-q")


@nox.session
def e2e(session: nox.Session) -> None:
    """Playwright end-to-end tests against a real ``ecw serve`` (Chromium and Firefox)."""
    _run_suite(session, ["tests/e2e"], "-m", "e2e")


@nox.session
def report(session: nox.Session) -> None:
    """Report numbers, snapshots and PDF checks."""
    _run_suite(session, ["tests/report"])


@nox.session
def security(session: nox.Session) -> None:
    """Network capture during end-to-end runs; zero outbound connections (REQ-14.1-09).

    The unit checks (guard, static assets, URL scan) and the end-to-end capture run in
    separate processes: Playwright's sync API keeps an event loop running in the main
    thread, which the guard's ``asyncio.run`` tests cannot share.
    """
    _run_suite(session, ["tests/security"], "-m", "not e2e")
    _run_suite(session, ["tests/security"], "-m", "e2e")


@nox.session
def clean_install(session: nox.Session) -> None:
    """The release wheel in a fresh venv, dependencies from a local wheelhouse only
    (REQ-3-01, REQ-15-09): build the app and the wheel, fill .wheelhouse/ (the only step
    that needs the network), then install with --no-index and run the install's tests."""
    import glob
    import os
    import tempfile

    session.run("npm", "--prefix", "frontend", "ci", external=True)
    session.run("npm", "--prefix", "frontend", "run", "build", external=True)
    dist = Path(tempfile.mkdtemp(prefix="ecw-dist-"))
    session.run("uv", "build", "--wheel", "--out-dir", str(dist), external=True)
    wheel = glob.glob(str(dist / "ecw-*.whl"))[0]
    house = Path(".wheelhouse")
    reqs = dist / "runtime-requirements.txt"
    session.run(
        "uv", "export", "--no-dev", "--no-hashes", "--no-emit-project", "--format",
        "requirements-txt", "-q", "-o", str(reqs), external=True,
    )  # fmt: skip
    session.run(
        "uvx", "--from", "pip==25.3", "pip", "download", "-r", str(reqs), "-d", str(house),
        "--only-binary=:all:", "-q", external=True,
    )  # fmt: skip
    env = {"ECW_WHEEL": wheel, "ECW_WHEELHOUSE": str(house.resolve())}
    os.environ.update(env)
    session.run(
        "pytest", "tests/e2e/test_clean_install.py", "tests/security/test_no_remote_urls.py",
        "-q", env=env,
    )  # fmt: skip


@nox.session
def statistical(session: nox.Session) -> None:
    """Monte Carlo validation against ground truth (S1-S17)."""
    _run_suite(session, ["tests/statistical"], "-m", "statistical or slow")


@nox.session
def perf(session: nox.Session) -> None:
    """Performance budgets (spec §15). Each run is saved (``.benchmarks/``, kept between
    nightly runs by the CI cache) and written to ``perf-results.json`` (the artifact);
    once a previous run exists, a slowdown of more than 25% fails (REQ-14.1-08)."""
    storage = Path(".benchmarks")
    previous = storage.is_dir() and any(storage.rglob("*.json"))
    compare = ["--benchmark-compare", "--benchmark-compare-fail=min:25%"] if previous else []
    _run_suite(
        session,
        ["tests/perf"],
        "-m",
        "perf",
        "--benchmark-autosave",
        f"--benchmark-storage=file://{storage.resolve().as_posix()}",
        "--benchmark-json=perf-results.json",
        *compare,
    )


@nox.session
def nightly(session: nox.Session) -> None:
    """Fast suite with the nightly Hypothesis profile (5,000 examples)."""
    session.env["HYPOTHESIS_PROFILE"] = "nightly"
    _run_suite(session, FAST_PATHS, "-m", FAST_MARKERS)


@nox.session(name="slow")
def slow(session: nox.Session) -> None:
    """Slow tests for one milestone: ``nox -s slow -- tests/unit/synth``."""
    _run_suite(session, list(session.posargs) or ["tests"], "-m", "slow or statistical")
