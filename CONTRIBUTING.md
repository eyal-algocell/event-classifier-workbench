# Contributing to ECW

Thanks for helping. ECW is used to defend decisions with numbers, so changes are held to
a few firm rules. Please read them before opening a pull request.

## Setting up

Follow the quick start in the [README](README.md), then install the test browsers:

```
uv run playwright install chromium firefox
```

## The rules

These come from the [developer guide](docs/DEVELOPER_GUIDE.md), which explains each one:

- **Test first.** Write the failing test, then the code. A pull request that changes behaviour without a test is not ready.
- **Explicit seeds.** Every random draw takes a seed. Results must be identical across runs and platforms (`tests/unit/test_determinism_golden.py`).
- **The engine is never mocked.** `ecw/core` is tested as it is.
- **Expected values come from outside the code under test:** a reference library, the synthetic datasets' analytical truth, or the definition written out by hand.
- **Tolerances are calibrated, not tuned.** Never loosen a tolerance, skip a test or mark it xfail to get green. A new tolerance is recorded with its calibration in [docs/DECISIONS.md](docs/DECISIONS.md).
- **Data never leaves the machine.** No CDN assets, no telemetry, no outbound requests, server bound to 127.0.0.1. The security tests (`uv run nox -s security`) enforce this; a change that needs an exception must say so in the pull request.
- **Traceability.** A change to a requirement's behaviour updates its row in [docs/TRACEABILITY.md](docs/TRACEABILITY.md); `uv run python scripts/check_traceability.py` must report 0 problems.
- **UI changes** pass their Playwright tests, and their screenshots (`tests/e2e/screenshots/`) are reviewed.

## Before you open a pull request

```
uv run nox -s lint types fast frontend
```

Add `report`, `e2e` or `security` when you touch those areas. On every pull request, CI
runs lint, types, fast, frontend, report, e2e and security, plus a clean install from
the built wheel, on Linux and Windows. The `statistical` and `perf` levels run nightly.

## Reporting a problem

Open an issue with:
- what you did;
- what you expected;
- what happened;
- your OS and `uv run ecw --version`.

If the problem involves a data file, please reproduce it with a synthetic dataset
(`uv run ecw synth --help`) rather than attaching real data.
