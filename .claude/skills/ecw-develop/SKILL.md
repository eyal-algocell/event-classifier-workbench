---
name: ecw-develop
description: Change the ECW (Event Classifier Workbench) codebase itself: fix a bug, add a threshold criterion, metric, model family, API route, report section or synthetic dataset, change the React frontend, or run and interpret its test suites (nox lint/types/fast/report/e2e/security). Use this whenever you are editing files under ecw/, frontend/, tests/ or docs/ of the ECW repository, or the user asks how to test, extend or contribute to ECW, even if they don't mention the developer guide. For running analyses on data with ECW, use the ecw-analysis skill instead.
---

# Developing ECW

ECW is used to defend decisions with numbers, so the repository holds itself to rules
that are enforced by tests and review. Read `docs/DEVELOPER_GUIDE.md` (layout, worked
examples of adding a criterion, a metric and a model family) before your first change;
this skill is the checklist around it.

## Hard constraints — stop and ask the user before changing any of these

- **Confidentiality / security model.** The server binds to 127.0.0.1 only; no CDN
  assets, no telemetry, no outbound requests. `tests/security/` enforces it, including a
  scan of the package and the built wheel for remote URLs: build a loopback URL from
  `ecw.api.app.LOOPBACK`, never write an `http://` literal for another host.
- **Export formats** (the JSON report, the deployable classifier JSON, `schema_version`).
- **The Test lock** (Test opened once, every evaluation logged, repeated use warned).

## Testing rules

- **Test first.** Write the failing test, run it and see it fail for the right reason,
  then write the code (RED → GREEN).
- **Explicit seeds** for every random draw; results must match across runs and platforms
  (`tests/unit/test_determinism_golden.py`).
- **Never mock the engine** (`ecw/core`).
- **Expected values come from outside the code under test**: a reference library
  (scikit-learn, scipy, statsmodels), the synthetic datasets' analytic truth
  (`ecw/synth/data/*.truth.json`), or the definition written out by hand. Never assert
  that a function returns what the same function returned.
- **Never loosen a tolerance, skip or xfail** to get green. A new tolerance is calibrated
  (`scripts/calibrate_tolerances.py`) and recorded in `docs/DECISIONS.md`.
- **UI changes** are done only when their Playwright tests pass and you have looked at
  the screenshots they write under `tests/e2e/screenshots/`.

## Commands

Always through uv (`uv run ...`); bare `python` may be the wrong interpreter.

| What | Command | Time |
| --- | --- | --- |
| Lint + format check | `uv run nox -s lint` (fix: `uv run ruff format . && uv run ruff check --fix .`) | seconds |
| Types | `uv run nox -s types` (mypy strict) | ~1 min |
| Unit, property, reference, API, quick security | `uv run nox -s fast` | minutes |
| One test | `uv run pytest tests/unit/test_x.py::test_y -q` | |
| Frontend lint, Vitest, build | `uv run nox -s frontend` | minutes |
| Reports (HTML/PDF/JSON, snapshots) | `uv run nox -s report` | ~3 min |
| End-to-end (Playwright, Chromium + Firefox) | `uv run nox -s e2e` | ~45 min |
| Security | `uv run nox -s security` | |
| Statistical calibration, performance | `uv run nox -s statistical perf` | slow (nightly) |
| Clean install from the wheel | `uv run nox -s clean_install` | |
| Traceability | `uv run python scripts/check_traceability.py` (must report 0 problems) | seconds |

Run long sessions in the background with a generous timeout. On Windows an intermittent
hang of the test process has been seen (recorded in `docs/PROGRESS.md`); if a run stalls
with no output for many minutes, stop it and rerun before concluding anything.

## Where things live

- `ecw/core/` engine (no web imports — a test enforces it); `ecw/core/data/metrics.yaml`
  is the single source of every metric's explanation (UI, report, user guide).
- `ecw/api/` FastAPI app; routes in `ecw/api/routes/`; writes take `revision` and go
  through the session state so undo/redo works; long jobs return 202 + `task_id`
  (`ecw/api/tasks.py`). Errors are `ApiError(status, code, message, action)` — always
  give an `action` that tells the user what to do.
- `ecw/agent.py` the loopback-only Python client and `ecw api` command (see the
  ecw-analysis skill); `tests/api/test_agent_client.py`.
- `ecw/report/` Jinja2 templates with StrictUndefined — a missing key fails loudly; use
  `x is defined and x` for optional fields. Every printed number goes through `h.num` /
  `h.ci` so it is tagged and appears in the JSON export.
- `frontend/` React + TypeScript. After adding or renaming a route, regenerate the
  typed route list: `uv run python scripts/gen_api_types.py`.
- `ecw/synth/` synthetic datasets; rebuild data and truth with `scripts/build_synth.py`.

## Extending, in short (details and runnable examples in the developer guide)

- **Criterion**: `@register(name, maximize=..., constraint=...)` in
  `ecw/core/criteria.py`; validate params in `ecw/api/routes/single.py`; add to
  `frontend/src/screens/single/CriterionPicker.tsx`; reference test under
  `tests/unit/criteria/`.
- **Metric**: entry in `metrics.yaml` + line in `ecw.core.metrics.compute`
  (`test_catalog_matches_compute` keeps them in step); `uv run ecw docs`.
- **Model family**: `@register_family` in `ecw/core/models/fitted.py`; `FAMILIES` in
  `ecw/api/routes/models.py`; frontend `screens/combine/setup.tsx`; reference test
  against an independent implementation under `tests/reference/`.

## Finishing a change

1. Run `lint`, `types`, `fast`, plus `report` / `e2e` / `security` / `frontend` for the
   areas you touched. Paste the real output when you report; don't claim a pass you
   didn't see.
2. A behaviour change to a requirement updates its row in `docs/TRACEABILITY.md`; a
   ruling on an ambiguous point or a new dependency goes in `docs/DECISIONS.md`.
3. Commits name the task and requirement IDs they serve where they exist
   (e.g. `M12-T06: security suite (REQ-3-10, REQ-14.1-09)`). Work on a branch; the project merges with `--no-ff`
   after the full suite and a review.
