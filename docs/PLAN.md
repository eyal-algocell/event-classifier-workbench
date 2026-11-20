# Event Classifier Workbench (ECW) v1 — Implementation Plan

> **For agentic workers:** execute task by task with superpowers:subagent-driven-development (or superpowers:executing-plans). Each task heading carries a checkbox for status. Every task follows the loop in "How every task is executed" below.

**Status:** awaiting approval (Stage 2 gate). No production code is written before approval.

**Goal:** a local, offline web app that finds and explains thresholds, bands, rules and linear combinations separating true from false events, with honest evaluation and a report.

**Architecture:** a pure-Python engine (`ecw.core`) holds all numerics and has no web imports. A thin FastAPI layer (`ecw.api`) owns sessions, undo/redo and the test lock and serves a React/TypeScript single-page UI that only draws; every number comes from the engine. Reports (`ecw.report`) are rendered from one `ReportData` object built from the session, so HTML, PDF and JSON cannot disagree. Synthetic data (`ecw.synth`) computes its ground truth with SciPy only and never imports the engine.

**Tech stack:** Python 3.11+, NumPy, SciPy, scikit-learn, pandas, openpyxl, xlrd, PyYAML, FastAPI + uvicorn, Jinja2, Playwright (PDF and E2E), pypdf. React 18 + TypeScript strict, Vite, d3-scale/d3-shape/d3-contour, Vitest. Dev: pytest, Hypothesis, pytest-benchmark, statsmodels (test only), mypy, ruff, nox, uv.

**Spec:** `docs/SPEC.md`. Ambiguities and defaults: `docs/SPEC_NOTES.md` (N01–N57). Requirement IDs and test mapping: `docs/TRACEABILITY.md`.

## Global constraints

- Server binds 127.0.0.1 only. No CDN assets, no telemetry, no update checks, zero outbound requests (§3). Enforced by test.
- Release scope is v1 per §16. v2 items are listed under "Deferred" and are not built.
- `ecw.core` imports nothing from `fastapi`, `starlette`, `uvicorn`, `jinja2` or `ecw.api`/`ecw.report`.
- `ecw.synth` imports nothing from `ecw.core`. Ground truth is closed-form (SciPy) or large-sample Monte Carlo with NumPy/scikit-learn.
- Every random operation takes a seed derived from the session seed. No global RNG state. Shipped datasets use seed 20261120.
- Metric definitions live in `ecw/core/data/metrics.yaml`; tutorial content in `ecw/tutorials/*.yaml`. UI, report and tests read the same files.
- mypy strict and ruff clean; TypeScript strict and ESLint clean.
- Engine coverage: line ≥ 90%, branch ≥ 80%. Fast suite (unit + property + reference + api) under 5 minutes.
- Expected values in tests come from the spec, analytical formulas, reference libraries or `truth.json`. Never from ECW output. No tolerance is loosened, no test skipped or xfailed to get green.
- Class colors: one colorblind-safe pair (blue = true, orange = false) everywhere. Rates as `91.3%` (guided) or 3 significant digits (expert); CIs as `[88.1, 94.0]`; thousands separators on counts.
- Dependencies pinned in `uv.lock`; each one justified in `docs/DECISIONS.md`.

## Review focus

Inputs the spec implies but its test tables do not exercise. Each is pinned by a test in the named task.

1. A feature whose values are all missing after handling choices, or missing for one whole class → excluded from ranking with a message, no crash (M3-T22).
2. A header with duplicate, empty or whitespace-only column names → columns are renamed `name`, `name_2`, `column_7` and the rename is reported (M2-T01).
3. A label column that is numeric 0/1 stored as `0.0`/`1.0`, or booleans from Excel → mapped like `0`/`1` (M2-T05).
4. The session folder is read-only, full, or the session file is truncated on reload → error with a suggested action; the last good autosave is kept (M8-T13).
5. Two browser tabs open on the same session → the second write is rejected with a "session changed elsewhere, reload" message instead of silently diverging (M8-T03).

## How every task is executed

1. Write the tests listed under **Tests first**. Run them; confirm they fail for the stated reason.
2. Write the minimum code to pass.
3. Run the task's **Done when** command, then the fast suite: `nox -s fast`.
4. Refactor with tests green.
5. Set the task checkbox here and the status in `docs/TRACEABILITY.md`.
6. Commit: `feat(core): target-FPR criterion [M3-T14] (REQ-5.3-03, P9)`.

Per milestone: branch `m<N>-<slug>` in a git worktree → all tasks → `nox -s fast slow_m<N>` → independent review by a subagent that did not write the code (given the spec sections, the diff and the matrix rows) → fix findings → paste verification output into `docs/PROGRESS.md` → merge → next milestone.

## Repository layout

```
ecw/
  core/        rng, io, mapping, validate, dataset, profile, roc, metrics, catalog, rules, band,
               criteria, ci, bootstrap, split, split_checks, testlock, preprocess, models/, rulesearch,
               tree_rules, selection, deploy, export/, compare, errors, slices, warnings, format, data/metrics.yaml
  synth/       registry, truth_math, d01..d18, export, data/ (shipped csv, xlsx, truth.json)
  api/         app, security, session, state, tasks, routes/, static/ (built frontend)
  report/      data, sentences, caveats, svg, html, pdf, json, templates/
  tutorials/   schema, predicates, t1..t6.yaml, t8.yaml
  cli.py
frontend/      src/{app,state,api,format,charts,screens,drawer,tour,theme}, tests/
tests/         unit, property, reference, statistical, api, e2e, report, perf, security
docs/          SPEC, SPEC_NOTES, PLAN, TRACEABILITY, DECISIONS, PROGRESS, RELEASE_CHECKLIST, USER_GUIDE, DEVELOPER_GUIDE
scripts/       check_traceability.py, calibrate_tolerances.py, build_synth.py
```

## Deferred to v2 (not built)

Time-ordered split; manual row-range/brush split; linear SVM; direct operating-point optimizer; boosted-tree ceiling; C snippet export (and the C half of R9); metadata slices; datasets D14, D15; tutorials T7, T9; tests S15, S16; reliability (calibration) plot; Docker image (N07). Extension points left for them: split-mode registry, model-family registry, exporter registry, slice-provider interface, tutorial YAML loader.

## Top technical risks

| # | Risk | How the plan reduces it |
| --- | --- | --- |
| R1 | Slider latency (≤ 100 ms at 10,000 rows, ≤ 300 ms at 100,000) across server round-trip and five views. | Curve cached per (feature, part, direction); a slider move is an O(1) lookup (M8-T07). Client moves geometry only (N44). Latency measured from M8 onward, not first in M12. |
| R2 | Statistical gates that a correct implementation can fail: S2 coverage band is ±2 Monte Carlo SE wide at 500 replications; small-n DeLong (D16) under-covers; a greedy depth-2 tree may not solve XOR (S12); P14 is not a theorem. | S2 run early (M4-T02) and S12 measured as soon as the tree exists (M6-T10). On failure, a larger run establishes the true rate and I stop and report with evidence rather than adjust. P14 made true by construction (N31). |
| R3 | Exact label equality between engine, original-unit formula and generated snippet (R8, R9); float32 tree thresholds. | One canonical scorer in deployable form with a fixed summation order (N32); trees evaluated by ECW in float64 (N33). R8/R9 written before the exporters. |
| R4 | Offline PDF on Windows and Linux with page numbers and section headers, and no outbound traffic from the renderer. | Renderer behind an interface; Chromium with networking blocked plus pypdf stamping; WeasyPrint optional (N45). A spike task (M10-T07) runs first in M10 on both OSes. |
| R5 | Cross-platform determinism ≤ 1e-9 for iterative solvers (L1/elastic-net logistic regression) inside a 2 s fit budget. | Standardized inputs, tight solver tolerances, fixed seeds; measured in M6-T04 on both CI OSes. If the budget and the tolerance cannot both hold, stop and report. |

---

## M0 — Scaffold, tooling, offline harness (§3, §15, §14.1)

### [x] M0-T01 Repository and package skeleton
- **Spec:** REQ-3-03, REQ-15-16
- **Files:** `.gitignore`, `pyproject.toml`, `uv.lock`, `ecw/__init__.py`, `ecw/{core,synth,api,report}/__init__.py`, `ecw/cli.py`, `tests/unit/test_package.py`
- **Tests first:** `test_version_is_semver` — `ecw.__version__` matches `^\d+\.\d+\.\d+$`; `test_cli_version` — `ecw --version` exits 0 and prints the version; `test_requires_python_311` — `pyproject` `requires-python == ">=3.11"`.
- **Notes:** `git init`, branch `main`. Build backend hatchling. Console script `ecw = ecw.cli:main`. Python pinned to 3.11 for dev via uv.
- **Done when:** `uv run pytest tests/unit/test_package.py -q`
- **Depends:** —

### [x] M0-T02 Lint, types, pre-commit
- **Spec:** REQ-15-14
- **Files:** `pyproject.toml` (ruff, mypy), `.pre-commit-config.yaml`, `noxfile.py`
- **Tests first:** `nox -s lint` and `nox -s types` run and pass on the skeleton; a deliberately untyped function in a scratch file makes `nox -s types` fail (checked once by hand, noted in PROGRESS).
- **Notes:** mypy `strict = true` for `ecw/`. Ruff rules E, F, I, B, UP, NPY, S (NPY002 bans legacy global RNG). Pre-commit runs ruff, mypy, `check_traceability`.
- **Done when:** `nox -s lint types`
- **Depends:** M0-T01

### [x] M0-T03 Test harness, markers, coverage gate
- **Spec:** REQ-14.1-01, REQ-14.1-02
- **Files:** `pyproject.toml` (pytest, coverage), `tests/conftest.py`, `tests/unit/test_harness.py`, `noxfile.py`
- **Tests first:** `test_markers_registered` — `slow`, `statistical`, `perf`, `e2e`, `security` are registered and `--strict-markers` is on; `test_hypothesis_profiles` — profile `ci` has `max_examples == 200`, `nightly` has 5000.
- **Notes:** `nox -s fast` = unit + property + reference + api, excluding `slow`/`statistical`/`perf`/`e2e`; fails if `ecw.core` line coverage < 90 or branch < 80 (gate switched on at the end of M3, when the engine exists). `nox -s slow_m<N>` selects a milestone's slow tests by path.
- **Done when:** `nox -s fast`
- **Depends:** M0-T01

### [x] M0-T04 Import-boundary tests
- **Spec:** REQ-3-04, REQ-15-14
- **Files:** `tests/unit/test_import_boundaries.py`
- **Tests first:** `test_core_has_no_web_imports` — walk `ecw/core/**/*.py` with `ast`; no import of `fastapi`, `starlette`, `uvicorn`, `jinja2`, `ecw.api`, `ecw.report`; `test_synth_does_not_import_core` — no import of `ecw.core` under `ecw/synth`.
- **Done when:** `uv run pytest tests/unit/test_import_boundaries.py -q`
- **Depends:** M0-T01

### [x] M0-T05 Network guard
- **Spec:** REQ-3-10, REQ-3-12, REQ-15-10, REQ-14.1-09
- **Files:** `ecw/_netguard.py`, `tests/conftest.py`, `tests/security/test_netguard.py`
- **Tests first:** `test_outbound_connect_is_blocked` — `socket.create_connection(("192.0.2.1", 80), timeout=0.1)` raises `OutboundBlocked` before any packet is sent; `test_dns_lookup_is_blocked` — `socket.getaddrinfo("example.com", 80)` raises; `test_loopback_allowed` — connect to a local listening socket on 127.0.0.1 succeeds; `test_guard_records_attempts` — blocked attempts are appended to the guard log.
- **Notes:** `install(log_path)` adds a `sys.addaudithook` for `socket.connect`, `socket.getaddrinfo`, `socket.sendto`; allows 127.0.0.0/8, `::1`, `localhost`. Installed for the whole pytest session in `conftest.py`, and in the server when `ECW_NETGUARD=1`.
- **Done when:** `uv run pytest tests/security/test_netguard.py -q`
- **Depends:** M0-T03

### [x] M0-T06 Seed derivation
- **Spec:** REQ-15-11, REQ-9.1-08, REQ-7.1-07
- **Files:** `ecw/core/rng.py`, `tests/unit/test_rng.py`
- **Tests first:** `test_child_seed_deterministic` — `child_seed(7, "split")` equal across calls and across a fresh subprocess; `test_child_seed_differs_by_key` — `"split"` ≠ `"bootstrap"`; `test_child_seed_differs_by_parent` — parent 7 ≠ 8; `test_no_global_rng_use` — grep `ecw/` for `np.random.seed(` and `random.seed(`: none.
- **Notes:** `child_seed(seed: int, *keys: str) -> int` via `SeedSequence([seed, *sha256(key)[:8] as ints])`; `rng_for(seed, *keys) -> np.random.Generator` (PCG64).
- **Done when:** `uv run pytest tests/unit/test_rng.py -q`
- **Depends:** M0-T01

### [x] M0-T07 CI workflows
- **Spec:** REQ-14.1-01..10 (when each level runs), REQ-15-09
- **Files:** `.github/workflows/{commit.yml,merge.yml,nightly.yml}`, `noxfile.py`, `tests/unit/test_ci_config.py`
- **Tests first:** `test_workflows_cover_every_level` — parse the YAML; `commit` runs sessions `lint types fast`; `merge` adds `e2e report security`; `nightly` adds `statistical perf` with `HYPOTHESIS_PROFILE=nightly`; matrix contains `ubuntu-latest` and `windows-latest`.
- **Notes:** Workflows only call nox sessions, so local runs equal CI. I can verify the nox sessions locally; the workflows themselves run only once a GitHub remote exists (N53).
- **Done when:** `uv run pytest tests/unit/test_ci_config.py -q`
- **Depends:** M0-T03

### [x] M0-T08 Traceability checker and project docs
- **Spec:** prompt §4.2, §5.1
- **Files:** `scripts/check_traceability.py`, `tests/unit/test_traceability.py`, `docs/DECISIONS.md`, `docs/PROGRESS.md`
- **Tests first:** `test_every_v1_req_has_task_and_test` — each v1 row has ≥ 1 task ID and either a test function or `manual`; `test_task_ids_exist_in_plan` — every task ID in the matrix is a heading in PLAN.md and every PLAN task appears in the matrix; `test_passing_rows_point_to_real_tests` — for status `passing`, `file::function` exists.
- **Notes:** `DECISIONS.md` is seeded from SPEC_NOTES N01–N57 and the dependency list with reasons.
- **Done when:** `uv run pytest tests/unit/test_traceability.py -q`
- **Depends:** M0-T01

### [x] M0-T09 Frontend scaffold and no-external-URL check
- **Spec:** REQ-3-05, REQ-15-14
- **Files:** `frontend/{package.json,package-lock.json,vite.config.ts,tsconfig.json,eslint.config.js,index.html,src/main.tsx}`, `frontend/tests/smoke.test.ts`, `tests/security/test_static_assets.py`
- **Tests first:** Vitest `renders app shell`; `test_built_assets_have_no_external_urls` — after `npm run build`, every `http(s)://` in `ecw/api/static/**` is in an allowlist of non-fetched identifiers (`www.w3.org` XML namespaces, license URLs in comments); `test_tsconfig_strict` — `"strict": true`.
- **Notes:** Vite builds into `ecw/api/static/`. Exact versions pinned; Node 20.11 is the floor. Fonts via `@fontsource-variable/inter` (bundled, OFL).
- **Done when:** `npm --prefix frontend run lint && npm --prefix frontend test && npm --prefix frontend run build && uv run pytest tests/security/test_static_assets.py -q`
- **Depends:** M0-T01

---

## M1 — Synthetic datasets and ground truth (§12)

All truth values are produced by `ecw/synth/truth_math.py` (SciPy only) or recorded by the generator as it injects defects.

### [x] M1-T01 Generator framework
- **Spec:** REQ-12.1-01
- **Files:** `ecw/synth/registry.py`, `ecw/synth/__init__.py`, `tests/unit/synth/test_registry.py`
- **Tests first:** `test_generate_is_deterministic` — same args → identical arrays; `test_seed_changes_data`; `test_exact_class_counts` — `generate("D02", n=1000, prevalence=0.3)` has exactly 300 positives; `test_unknown_id_raises`; `test_v2_ids_not_registered` — `"D14"`, `"D15"` raise `NotInThisVersion`.
- **Notes:** `generate(dataset_id: str, *, n: int | None = None, prevalence: float | None = None, seed: int = 20261120, **params) -> SynthDataset` with `.frame: pandas.DataFrame`, `.truth: dict`, `.label_column: str`. Class counts are exact (`round(n·prevalence)`), rows shuffled with the seed.
- **Done when:** `uv run pytest tests/unit/synth/test_registry.py -q`
- **Depends:** M0-T06

### [x] M1-T02 Analytical truth helpers
- **Spec:** REQ-12.1-04
- **Files:** `ecw/synth/truth_math.py`, `tests/unit/synth/test_truth_math.py`
- **Tests first:** against the spec's printed values, abs tol 5e-4: `auc_equal_variance(d)` for d = 0, 0.5, 1, 1.5, 2, 3, 4 → 0.500, 0.638, 0.760, 0.856, 0.921, 0.983, 0.998; `youden_threshold_equal_variance(0, 4, 1) == 2.0`; `auc_mahalanobis(sqrt(2)) → 0.841`, `(sqrt(3)) → 0.890`; `mahalanobis([1,0], rho=0.8)` → AUC 0.881 and direction ∝ (1, −0.8); `same_mean_band(0.5, 2.0)` → edge 0.860, TPR 0.915, FPR 0.333, J 0.582; `binormal_auc(a=0.5, b=0.5) → 0.673` (Φ(a/√(1+b²)), by hand); `poisson_auc(3, 1.5)` equals a direct double sum over k ≤ 60.
- **Done when:** `uv run pytest tests/unit/synth/test_truth_math.py -q`
- **Depends:** M0-T01

### [x] M1-T03 D01, D02, D03
- **Spec:** D01, D02, D03
- **Files:** `ecw/synth/d01.py`, `d02.py`, `d03.py`, `tests/unit/synth/test_d01_d03.py`
- **Tests first:** default shapes (2,000×2, 5,000×6, 3,000×1 features + label) and 50% prevalence; D02 truth `auc` list equals the helper for d′ = 0…3 and `youden_threshold == d′/2`; D03 truth `direction == "lower"`, `auc == 0.856±5e-4`, `threshold == -0.75`; sample class means within 4 SE of the generating means.
- **Done when:** `uv run pytest tests/unit/synth/test_d01_d03.py -q`
- **Depends:** M1-T01, M1-T02

### [x] M1-T04 D04 and D11
- **Spec:** D04, D11
- **Files:** `ecw/synth/d04.py`, `d11.py`, `tests/unit/synth/test_d04_d11.py`
- **Tests first:** D04 truth `band == [-0.860, 0.860]±5e-4`, `tpr 0.915`, `fpr 0.333`, `j 0.582`, `single_threshold_auc == 0.5`; D11 truth has `a == 0.5`, `b == 0.5`, `auc == 0.673`, an `analytical_roc` (101 points, `TPR = Φ(a + b·Φ⁻¹(FPR))`), `best_single_j` and `best_outside_band_j` with `best_outside_band_j > best_single_j`; sample variances per class within 4 SE.
- **Notes:** Outside-band optimum from the two density-crossing points (roots of the quadratic log-likelihood ratio).
- **Done when:** `uv run pytest tests/unit/synth/test_d04_d11.py -q`
- **Depends:** M1-T01, M1-T02

### [x] M1-T05 D05 rare events
- **Spec:** D05
- **Files:** `ecw/synth/d05.py`, `tests/unit/synth/test_d05.py`
- **Tests first:** 10,000 rows, exactly 100 positives, 5 features; truth `auc` = [0.921, 0.760, 0.5, 0.5, 0.5]; `always_false_accuracy == 0.99`; `average_precision_f1` equals `scipy.integrate.quad` of precision(t) d TPR(t) at prevalence 0.01 recomputed in the test with a different parametrization (integrating over FPR), rel tol 1e-6; `expected.pr_promoted is True`.
- **Done when:** `uv run pytest tests/unit/synth/test_d05.py -q`
- **Depends:** M1-T01, M1-T02

### [x] M1-T06 D06, D07, D08
- **Spec:** D06, D07, D08
- **Files:** `ecw/synth/d06.py`, `d07.py`, `d08.py`, `tests/unit/synth/test_d06_d08.py`
- **Tests first:** D06 truth single 0.760, best pair 0.841, all three 0.890, `direction == (1,1,1)/√3`; D07 truth `auc == [0.760, 0.500]`, `combined == 0.881`, `direction ∝ (1, −0.8)`, sample within-class correlation 0.8 ± 4 SE; D08 truth `combined == single == 0.856`, `expected.warnings` contains `V12` for (f1, f2), sample Pearson r > 0.95.
- **Done when:** `uv run pytest tests/unit/synth/test_d06_d08.py -q`
- **Depends:** M1-T01, M1-T02

### [x] M1-T07 D09 and D10
- **Spec:** D09, D10
- **Files:** `ecw/synth/d09.py`, `d10.py`, `tests/unit/synth/test_d09_d10.py`
- **Tests first:** D09 columns `distance_m` ∈ [0, 60], `angle_deg` ∈ [−5, 10]; truth `rule == {"op": "AND", "terms": [["distance_m", "<", 20], ["angle_deg", ">", 2]]}`, `max_accuracy == 0.95`, `prevalence == 0.2100±1e-4` (= 0.95·(1/3)(8/15) + 0.05·(1 − (1/3)(8/15))); observed prevalence within 4 SE; exactly `round(0.05·n)` labels flipped (recorded in truth). D10 truth `linear_auc == 0.5`, `max_accuracy == 0.95`, `recovering_term == "x1*x2"`.
- **Done when:** `uv run pytest tests/unit/synth/test_d09_d10.py -q`
- **Depends:** M1-T01

### [x] M1-T08 D12 and D16
- **Spec:** D12, D16
- **Files:** `ecw/synth/d12.py`, `d16.py`, `tests/unit/synth/test_d12_d16.py`
- **Tests first:** D12 values are non-negative integers; truth `auc == poisson_auc(3, 1.5)`; `expected.has_ties is True`; D12 truth `expected.warnings` does not contain `V7` (N20). D16 has 60 rows, 30 per class, truth `auc == 0.760`, `expected.warnings` contains `auc_ci_wide` and `expected.stability == "unstable"`.
- **Done when:** `uv run pytest tests/unit/synth/test_d12_d16.py -q`
- **Depends:** M1-T01, M1-T02

### [x] M1-T09 D13 dirty data
- **Spec:** D13, E1
- **Files:** `ecw/synth/d13.py`, `tests/unit/synth/test_d13.py`
- **Tests first:** (assertions made with plain pandas on the written CSV, not ECW) 2,000 base rows + 15 duplicates; labels drawn from {"Yes", "yes", "YES", "no", "No", "NO"}; exactly 2 empty labels; one column constant; one column has −999 in exactly `round(0.06·n)` rows; `"N/A"` strings present; ±inf count equals truth; NaN count per column equals truth. Truth has an entry for each of V2…V10 with `fires` and `rows`/`columns`: V2 `fires: false`, V3 `false`, V4 `rows: 2`, V10 `rows: 15`.
- **Notes:** Injection order: NaN → inf → sentinel → strings → constant column → label case → missing labels → duplicates copied from rows untouched by earlier steps. Each step records affected (row, column) pairs; overlaps are resolved in the bookkeeping, so the truth counts are what a correct validator must report.
- **Done when:** `uv run pytest tests/unit/synth/test_d13.py -q`
- **Depends:** M1-T03

### [x] M1-T10 D17 and D18
- **Spec:** D17, D18
- **Files:** `ecw/synth/d17.py`, `d18.py`, `ecw/synth/adas_features.py`, `tests/unit/synth/test_d17_d18.py`
- **Tests first:** D17 has 8,000 rows, 1,200 positives, 40 features; the feature table defines 5 informative (d′ = 0.5, 1.0, 1.5, 2.0, 2.5), 1 inverted, 1 band, 1 redundant pair, 1 suppressor pair, 29 noise (counts asserted); every feature has a name with a unit suffix (`ttc_s`, `distance_m`, `road_angle_deg`, …) and names are unique; missing cells are 2% ± 0.2% overall; truth has an analytical AUC per feature (affine unit transforms do not change it — asserted for one feature by recomputing from the standardized latent), `bayes_linear_direction` over the Gaussian features, and `tpr_at_fpr_0.01` for the best feature = Φ(2.5 − Φ⁻¹(0.99)) = 0.569 ± 5e-4. D18 = same model, n = 100,000, prevalence 10%, truth equal to D17's except n and prevalence.
- **Done when:** `uv run pytest tests/unit/synth/test_d17_d18.py -q`
- **Depends:** M1-T01, M1-T02

### [x] M1-T11 `truth.json` schema and writer
- **Spec:** REQ-12.1-03
- **Files:** `ecw/synth/truth.py`, `ecw/synth/truth.schema.json`, `tests/unit/synth/test_truth_schema.py`
- **Tests first:** every registered dataset's truth validates against the schema; required keys `id`, `name`, `seed`, `n`, `prevalence`, `params`, `features` (each with `auc`, `direction`, optional `threshold`/`band`), `expected.warnings`, `tolerances` (empty until calibrated); JSON round-trips losslessly; no NaN/Infinity literals in the file.
- **Done when:** `uv run pytest tests/unit/synth/test_truth_schema.py -q`
- **Depends:** M1-T03..T10

### [x] M1-T12 CSV/XLSX export and shipped copies
- **Spec:** REQ-12.1-02
- **Files:** `ecw/synth/export.py`, `scripts/build_synth.py`, `ecw/synth/data/*`, `ecw/cli.py` (`ecw synth <id> [--out]`), `tests/unit/synth/test_shipped.py`
- **Tests first:** `test_shipped_csv_reproducible` — regenerating each shipped dataset with seed 20261120 gives byte-identical CSV; `test_xlsx_matches_csv` — values equal cell by cell; `test_shipped_set` — csv, xlsx and truth.json exist for D01–D13, D16, D17; only truth.json for D18 (N08); `test_cli_synth_d18` — writes 100,000 rows (marked `slow`).
- **Notes:** Values rounded to 6 decimals on write; truth describes the generating model, so rounding does not affect it.
- **Done when:** `uv run pytest tests/unit/synth -q`
- **Depends:** M1-T11

### [x] M1-T13 Monte Carlo cross-check of the truth files
- **Spec:** REQ-12.1-03, prompt §4.3
- **Files:** `tests/statistical/test_truth_monte_carlo.py`
- **Tests first:** (`slow`, `statistical`) for each dataset generate n = 2,000,000 and compare to truth using scikit-learn/NumPy only: per-feature `roc_auc_score` within 4 SE (Hanley–McNeil SE); D04 band TPR/FPR at ±0.860 within 4 binomial SE; D05 AP via `average_precision_score` within 4 empirical SE (20 draws); D09/D10 accuracy of the true rule within 4 SE of 0.95; D06/D07 AUC of the truth direction's projection within 4 SE.
- **Done when:** `uv run pytest tests/statistical/test_truth_monte_carlo.py -q -m slow`
- **Depends:** M1-T11

---

## M2 — Ingestion, mapping, validation, profile (§4)

### [x] M2-T01 CSV/TSV reader
- **Spec:** REQ-4-01, REQ-4-03, V1, E11
- **Files:** `ecw/core/io.py`, `tests/unit/io/test_csv.py`
- **Tests first:** parametrized over delimiter {`,` `;` tab `|`} × encoding {utf-8, utf-8-sig, cp1252} × newline {LF, CRLF}: same table read back; `test_decimal_comma` — `1,5;2,25` with `;` reads 1.5, 2.25; `test_ambiguous_decimal_is_clear_error` — message names the column; `test_header_only_or_one_column_is_V1_error`; `test_empty_file_is_V1_error`; `test_duplicate_and_blank_headers_renamed` — `a,a,,` → `a`, `a_2`, `column_3`, `column_4` and the rename is reported (review focus 2).
- **Notes:** `read_table(path, *, sheet: str | None = None) -> RawTable` with `.columns`, `.cells` (strings as read), `.row_ids` (file row numbers, header = 1, N24), `.source` (name, sha256, size), `.notes`.
- **Done when:** `uv run pytest tests/unit/io/test_csv.py -q`
- **Depends:** M0-T01

### [x] M2-T02 Excel reader
- **Spec:** REQ-4-02, E10
- **Files:** `ecw/core/io.py`, `tests/unit/io/test_excel.py`, `tests/fixtures/make_excel.py`
- **Tests first:** `test_list_sheets` — a 3-sheet workbook returns 3 names and `read_table` without `sheet` raises `SheetChoiceRequired(names)`; `test_formula_cached_values_read` — a cell `=A2*2` saved with cached value 6 reads 6; `test_formula_without_cached_value_is_clear_error`; `test_merged_header_flagged` — merged header cells add a `merged_header` note naming the range; `test_xls_read` — a `.xls` fixture reads the same values.
- **Notes:** openpyxl `data_only=True` for `.xlsx`, xlrd for `.xls`. Fixtures are built by the test helper with openpyxl (formulas with cached values written explicitly).
- **Done when:** `uv run pytest tests/unit/io/test_excel.py -q`
- **Depends:** M2-T01

### [x] M2-T03 File limits
- **Spec:** REQ-15-07, E12
- **Files:** `ecw/core/io.py`, `tests/unit/io/test_limits.py`
- **Tests first:** `test_size_over_200mb_refused` — a sparse 201 MB file is refused before parsing, message states the limit and the file's size; `test_rows_over_limit_refused` and `test_columns_over_limit_refused` with limits injected small (10 rows / 5 columns); `test_50mb_accepted` (`slow`) — a generated 50 MB CSV parses.
- **Notes:** Limits are constants `MAX_BYTES = 200·2²⁰`, `MAX_ROWS = 1_000_000`, `MAX_COLS = 500`, overridable in tests.
- **Done when:** `uv run pytest tests/unit/io/test_limits.py -q`
- **Depends:** M2-T01

### [x] M2-T04 Column typing
- **Spec:** REQ-4-07, V8
- **Files:** `ecw/core/mapping.py`, `tests/unit/test_typing.py`
- **Tests first:** `test_numeric_at_95_percent` — 95 floats + 5 strings is numeric; 94 + 6 is not; missing cells (empty, `NaN`, `null`, case-insensitive) are excluded from the denominator; `test_non_numeric_examples` — returns the first 5 distinct offending strings and their row IDs; `test_inf_tokens_parse` — `inf`, `-inf`, `Infinity` parse to ±inf.
- **Done when:** `uv run pytest tests/unit/test_typing.py -q`
- **Depends:** M2-T01

### [x] M2-T05 Role inference and mapping model
- **Spec:** REQ-4-04..06, REQ-4-08..11
- **Files:** `ecw/core/mapping.py`, `tests/unit/test_mapping.py`
- **Tests first:** label picked by name among several two-valued columns (`label`, `class`, `gt`, `is_event`, case-insensitive); the only two-valued column is picked whatever its name; several unnamed two-valued columns → `label is None`; positive value for each of `true/1/yes/T/pos` in mixed case; `0.0/1.0` and Excel booleans map like `0/1` (review focus 3); unknown pair (`event`/`noise`) → last in sort order with `needs_confirmation`; `swap_positive()` flips it; group/time/metadata are never inferred; non-numeric, non-label columns default to `ignore`; assigning two labels raises.
- **Notes:** `infer_mapping(raw) -> ColumnMapping`; roles enum `label, feature, group, time, metadata, ignore`.
- **Done when:** `uv run pytest tests/unit/test_mapping.py -q`
- **Depends:** M2-T04

### [x] M2-T06 Validation framework; V1, V2, V3
- **Spec:** REQ-4-12, V1, V2, V3, E2, E3, E7
- **Files:** `ecw/core/validate.py`, `tests/unit/validate/test_errors.py`
- **Tests first:** `Finding` has `rule`, `severity ∈ {error, warning, info}`, `message`, `rows`, `columns`, `details`; V2 with labels `{" Yes", "yes", "NO", "no "}` passes (trim + case-fold); V2 with three values lists each value and count (E3); one class only → V2 error and `analysis_allowed is False` (E2); V3: 9 rows in a class → error, 10 → warning, 29 → warning, 30 → none; n = 2 per class → V3 error, no exception (E7); Hypothesis: `validate` never raises for any table of 0–50 rows with arbitrary cell strings.
- **Done when:** `uv run pytest tests/unit/validate/test_errors.py -q`
- **Depends:** M2-T05

### [x] M2-T07 V4, V5 and missing-value policies
- **Spec:** V4, V5
- **Files:** `ecw/core/validate.py`, `ecw/core/dataset.py`, `tests/unit/validate/test_missing.py`
- **Tests first:** V4 — 2 empty labels → warning with `rows == 2`, those rows absent from the prepared dataset; V5 — per-feature missing counts; policy `exclude` (default) drops the row only for that feature (other features keep it); `impute_median` fills with the median of non-missing values; `drop_row` removes the row for all features; counts of affected rows reported per policy.
- **Notes:** `prepare(raw, mapping, choices: HandlingChoices) -> Dataset`; `Dataset.feature(name) -> FeatureView(x, y, row_ids)` with missing rows removed per policy; `Dataset.matrix(names) -> (X with NaN, y, row_ids)`.
- **Done when:** `uv run pytest tests/unit/validate/test_missing.py -q`
- **Depends:** M2-T06

### [x] M2-T08 V6, V7, V8
- **Spec:** V6, V7, V8
- **Files:** `ecw/core/validate.py`, `tests/unit/validate/test_values.py`
- **Tests first:** V6 — ±inf counted; default treats as missing; `clip` option replaces with the finite min/max; V7 — fires for −999 in 6% of rows of a N(0,1) column; does not fire at 5.0% exactly ("> 5%"), on Poisson counts (0 is 14% of rows), on a two-valued column, or on a column flagged V9 (N20); confirming "treat as missing" turns those cells into missing; V8 — `"N/A"` strings in a numeric column → warning with first 5 examples; cells become missing.
- **Done when:** `uv run pytest tests/unit/validate/test_values.py -q`
- **Depends:** M2-T07

### [x] M2-T09 V9, V10
- **Spec:** V9, V10, E4 (validation half)
- **Files:** `ecw/core/validate.py`, `tests/unit/validate/test_constant_dup.py`
- **Tests first:** V9 — constant column fires; 99.1% one value fires; exactly 99.0% does not; feature is marked `excluded_from_ranking` but stays in the dataset; V10 — 15 copied rows → `rows == 15` (copies beyond the first occurrence); rows equal on features but different label are not duplicates; NaN in the same positions compares equal; duplicates are kept.
- **Done when:** `uv run pytest tests/unit/validate/test_constant_dup.py -q`
- **Depends:** M2-T07

### [x] M2-T10 V11, V12
- **Spec:** V11, V12
- **Files:** `ecw/core/validate.py`, `tests/unit/validate/test_info.py`
- **Tests first:** V11 — minority 4.9% → info; 5.0% → none; `pr_promoted(prevalence)` true below 10%, false at 10% (N09); V12 — a pair with Pearson 0.96 listed; Spearman-only case (monotone nonlinear, Pearson 0.90, Spearman 1.0) listed; 0.95 exactly not listed; correlations use pairwise-complete rows; reference values from `scipy.stats.pearsonr`/`spearmanr`.
- **Done when:** `uv run pytest tests/unit/validate/test_info.py -q`
- **Depends:** M2-T07

### [x] M2-T11 Handling choices record
- **Spec:** REQ-4-17
- **Files:** `ecw/core/dataset.py`, `tests/unit/test_handling_choices.py`
- **Tests first:** `HandlingChoices` round-trips through JSON; `summary()` lists for V5–V8 the choice per feature and the affected row counts; changing a choice changes `Dataset.fingerprint`; default choices equal the spec defaults (V5 exclude, V6 missing, V7 unconfirmed = keep, V8 missing).
- **Done when:** `uv run pytest tests/unit/test_handling_choices.py -q`
- **Depends:** M2-T08

### [x] M2-T12 Profile statistics
- **Spec:** REQ-4-13, REQ-4-14
- **Files:** `ecw/core/profile.py`, `tests/unit/test_profile.py`
- **Tests first:** summary — rows, features, class counts, ratio, missing total, on a hand-made 8-row table; per-feature min, max, mean, median, std (ddof = 1), missing %, unique count vs NumPy on random data (1e-12); default sort key is AUC descending with V9 features last; label "all data, descriptive only" present in the result.
- **Notes:** AUC and KS columns are filled by M3-T22.
- **Done when:** `uv run pytest tests/unit/test_profile.py -q`
- **Depends:** M2-T11

### [x] M2-T13 Histograms, KDE, box-plot statistics
- **Spec:** REQ-4-15
- **Files:** `ecw/core/profile.py`, `tests/unit/test_distributions.py`
- **Tests first:** both classes share identical bin edges; counts per class sum to class sizes; counts equal `numpy.histogram` with the same edges; integer features get integer-centered bins; KDE values equal `scipy.stats.gaussian_kde` on a grid (1e-9); box stats (quartiles, whiskers at 1.5 IQR, outlier count) equal a hand computation on 11 values; constant feature → single bin, no exception.
- **Notes:** Bin count by Freedman–Diaconis on the pooled data, clamped to [10, 60].
- **Done when:** `uv run pytest tests/unit/test_distributions.py -q`
- **Depends:** M2-T12

### [x] M2-T14 Clustered Spearman heatmap
- **Spec:** REQ-4-16
- **Files:** `ecw/core/profile.py`, `tests/unit/test_correlation.py`
- **Tests first:** matrix equals `scipy.stats.spearmanr` (pairwise complete) to 1e-12; symmetric with unit diagonal; order is a permutation of the features; two blocks of mutually correlated features come out contiguous; constant features are placed last with NaN correlations.
- **Notes:** Average-linkage clustering on `1 − |ρ|`, leaf order from SciPy.
- **Done when:** `uv run pytest tests/unit/test_correlation.py -q`
- **Depends:** M2-T12

### [x] M2-T15 D13 exact warnings; extreme values
- **Spec:** E1, E8 (ingestion half), D13
- **Files:** `tests/unit/validate/test_d13_exact.py`, `tests/unit/io/test_extremes.py`
- **Tests first:** `test_d13_findings_equal_truth` — reading the shipped D13 CSV and XLSX gives exactly the findings in `D13.truth.json`: same rule set, severities, row counts, columns; `test_extreme_values_survive` — a CSV with `1e300`, `-1e300`, `-0.0`, `5e-324` reads back bit-identical and profile statistics are finite.
- **Done when:** `uv run pytest tests/unit/validate/test_d13_exact.py tests/unit/io/test_extremes.py -q`
- **Depends:** M1-T12, M2-T10

---

## M3 — Single-feature engine and metric catalog (§5, §6)

Shared test helpers (`tests/helpers/datasets.py`): `shipped(id)` loads a shipped dataset and its truth; `random_binary(n, ties, seed)` builds random data for reference tests; Hypothesis strategy `labeled_feature()` yields (x, y) with 2–200 rows, both classes present, values from a mix of small integers (ties) and floats.

### [x] M3-T01 Threshold grid and confusion curve
- **Spec:** REQ-5.2-01, P5, P6, E8, E9
- **Files:** `ecw/core/roc.py`, `tests/unit/roc/test_grid.py`, `tests/property/test_counts.py`
- **Tests first:** x = [1, 2, 2, 5] → grid `[-inf, 1.5, 3.5, +inf]`; two unique values → exactly one finite threshold (E9); x = [−1e300, 1e300] → midpoint 0.0, no overflow warning (E8); adjacent floats `a`, `nextafter(a)` → threshold is the upper value and separates them; `-0.0` and `0.0` are one unique value; subnormals 5e-324, 1e-323 get a threshold that separates them. Property P5: `tp + fn == P` and `fp + tn == N` at every threshold. Property P6: for direction `upper`, TPR and FPR are non-increasing along the increasing grid.
- **Notes:** `threshold_grid(x) -> ndarray`; `confusion_curve(x, y, direction: Literal["upper","lower"]) -> Curve(thresholds, tp, fp, P, N, direction)`; one sort plus cumulative counts per unique value. Midpoint `a/2 + b/2` (N11).
- **Done when:** `uv run pytest tests/unit/roc/test_grid.py tests/property/test_counts.py -q`
- **Depends:** M2-T07

### [x] M3-T02 ROC points
- **Spec:** REQ-5.2-02, R2, P7, E6
- **Files:** `ecw/core/roc.py`, `tests/reference/test_roc_points.py`, `tests/property/test_roc_shape.py`
- **Tests first:** R2 — `(fpr, tpr)` equal `sklearn.metrics.roc_curve(y, x, drop_intermediate=False)` arrays to 1e-12 on the 16 shipped datasets (every feature) and 1,000 `random_binary` cases; a value shared by both classes yields one diagonal segment (both coordinates change in one step); all values tied (E6) → points are exactly `[(0,0), (1,1)]`; P7 — first point (0,0), last (1,1).
- **Done when:** `uv run pytest tests/reference/test_roc_points.py tests/property/test_roc_shape.py -q`
- **Depends:** M3-T01

### [x] M3-T03 AUC
- **Spec:** REQ-5.2-03, R1, R4, P1, P2, P3, P4, P7
- **Files:** `ecw/core/roc.py`, `tests/reference/test_auc.py`, `tests/property/test_auc_invariants.py`
- **Tests first:** R1 — equals `roc_auc_score` to 1e-12 on shipped datasets and 1,000 random; R4 — equals `mannwhitneyu(pos, neg).statistic / (n₊·n₋)` to 1e-12; P1 — unchanged under `exp`, `x³`, `2x + 1` and a random strictly increasing piecewise-linear map; P2 — swapped labels or negated feature give `1 − AUC` (1e-12); P3 — a random permutation of rows leaves ROC points, AUC, pAUC and AP bit-identical; P4 — duplicating every row leaves AUC and all rates unchanged and doubles `tp, fp, P, N`; P7 — `0 ≤ AUC ≤ 1`; E6 all tied → exactly 0.5.
- **Notes:** `auc(curve) -> float` by trapezoid over ROC points.
- **Done when:** `uv run pytest tests/reference/test_auc.py tests/property/test_auc_invariants.py -q`
- **Depends:** M3-T02

### [x] M3-T04 Partial AUC
- **Spec:** REQ-5.2-04, REQ-6.3-13
- **Files:** `ecw/core/roc.py`, `tests/reference/test_pauc.py`
- **Tests first:** standardized value equals `roc_auc_score(y, x, max_fpr=α)` to 1e-12 for α ∈ {0.01, 0.1, 0.5} on shipped and random data; raw equals `(2·std − 1)·(α − α²/2) + α²/2` (McClish inverted, by hand); α = 1 → raw = AUC; chance diagonal → raw = α²/2 and standardized 0.5; perfect ROC → raw = α, standardized 1; default α is 0.1; α ≤ 0 or > 1 raises `ValueError`.
- **Notes:** `partial_auc(curve, alpha=0.1) -> PartialAuc(raw, standardized, alpha)`; linear interpolation of the ROC at FPR = α.
- **Done when:** `uv run pytest tests/reference/test_pauc.py -q`
- **Depends:** M3-T03

### [x] M3-T05 PR curve and average precision
- **Spec:** REQ-5.2-05, R3, REQ-6.3-14
- **Files:** `ecw/core/roc.py`, `tests/reference/test_pr.py`
- **Tests first:** R3 — AP equals `average_precision_score` to 1e-12 on shipped and random data, for both directions (lower direction compared with `−x`); precision/recall arrays equal `precision_recall_curve` after aligning its ordering; precision at the trivial point is reported as NaN in `metrics` but the curve's end point follows scikit-learn (recall 0, precision 1); AP of a constant feature equals prevalence.
- **Done when:** `uv run pytest tests/reference/test_pr.py -q`
- **Depends:** M3-T01

### [x] M3-T06 Metric functions
- **Spec:** REQ-6.2-01, REQ-6.3-01..12, REQ-6.3-15, REQ-6.3-16
- **Files:** `ecw/core/metrics.py`, `tests/unit/test_metrics.py`, `tests/reference/test_metrics_sklearn.py`
- **Tests first:** for TP = 91, FN = 9, FP = 23, TN = 977 (the spec's example sentence): TPR 0.91, FNR 0.09, FPR 0.023, TNR 0.977, precision 91/114, NPV 977/986, accuracy 1068/1100, balanced accuracy 0.9435, F1 = 182/214, F2 by formula, MCC by formula, J 0.887, prevalence 100/1100 — each as an exact fraction compared at 1e-15; undefined cases return NaN, never raise: precision with TP + FP = 0, NPV with TN + FN = 0, MCC with any zero margin; reference: `f1_score`, `fbeta_score(β=2)`, `matthews_corrcoef`, `balanced_accuracy_score`, `accuracy_score` on 200 random confusion-compatible label vectors (1e-12); KS equals `scipy.stats.ks_2samp(pos, neg).statistic` (1e-12).
- **Notes:** `compute(tp, fp, fn, tn, *, beta=1.0) -> dict[str, float]` vectorized over arrays; `ks(curve_upper)`.
- **Done when:** `uv run pytest tests/unit/test_metrics.py tests/reference/test_metrics_sklearn.py -q`
- **Depends:** M3-T01

### [x] M3-T07 Metric catalog `metrics.yaml`
- **Spec:** REQ-6-01, REQ-6.1-01, REQ-6.3-01..17
- **Files:** `ecw/core/data/metrics.yaml`, `ecw/core/catalog.py`, `tests/unit/test_catalog.py`
- **Tests first:** catalog has exactly the 17 rows of §6.3 (log loss and Brier as two entries → 18 keys); each entry has the six fields in order `name` (+ `aliases`), `meaning`, `formula`, `your_data`, `when_it_matters`, `pitfall` (pitfall may be empty only where §6.3 shows "—"); `meaning` contains no math symbols (`/ = ≥ ≤ Σ √`); `formula`, `meaning` and `pitfall` text equal the §6.3 table cells (table transcribed in the test); every key returned by `metrics.compute` has a catalog entry and vice versa for count-based metrics; each entry's machine-readable `expr` evaluated on 100 random confusion matrices equals `metrics.compute` (1e-12).
- **Notes:** `expr` is a small arithmetic expression over `TP, FP, TN, FN, P, N, beta`, parsed with `ast` and a whitelist of nodes.
- **Done when:** `uv run pytest tests/unit/test_catalog.py -q`
- **Depends:** M3-T06

### [x] M3-T08 "Your data now" and event sentences
- **Spec:** REQ-6.1-02, REQ-5.4-05 (sentence)
- **Files:** `ecw/core/catalog.py`, `ecw/core/format.py`, `tests/unit/test_explanations.py`, `tests/fixtures/format_cases.json`
- **Tests first:** `your_data("tpr", TP=91, FN=9, ...)` → formula line `91 / (91 + 9) = 91.0%` and sentence `91 of 100 true events are caught`; operating-point sentence for FPR 0.023, TPR 0.91 → exactly `At this threshold, out of 1,000 false events, 23 are flagged as true; out of 100 true events, 91 are caught.`; undefined metric → `not defined here: no events were classified true`; format cases file drives `format_rate`, `format_ci`, `format_count`, `format_threshold` for guided and expert (e.g. 0.9134 → `91.3%` / `0.913`; CI → `[88.1, 94.0]`; 12345 → `12,345`).
- **Notes:** `format_cases.json` is also consumed by the frontend formatter test (M9-T03).
- **Done when:** `uv run pytest tests/unit/test_explanations.py -q`
- **Depends:** M3-T07

### [x] M3-T09 Direction detection and lock
- **Spec:** REQ-5.1-05, REQ-5.1-06, REQ-5.1-07, S6 (single-seed)
- **Files:** `ecw/core/direction.py`, `tests/unit/test_direction.py`
- **Tests first:** shipped D03 → `direction == "lower"`, `badge == "direction: lower is positive"`, corrected AUC within 3 analytical SE of 0.856; shipped D02 d′ = 2 → `upper`; AUC exactly 0.5 → `upper`; `lock="upper"` on D03 keeps `upper` and reports raw AUC < 0.5; `corrected_auc == max(auc, 1 − auc)` and is labeled `direction-corrected`.
- **Notes:** `resolve_direction(x, y, lock: Literal["auto","upper","lower"]="auto") -> DirectionResult(direction, auc_upper, corrected_auc, auto, badge)`.
- **Done when:** `uv run pytest tests/unit/test_direction.py -q`
- **Depends:** M3-T03

### [x] M3-T10 Rule forms and exact rule text
- **Spec:** REQ-5.1-01..04, REQ-5.2-01 (text), REQ-10.3-03 (threshold digits), E8
- **Files:** `ecw/core/rules.py`, `tests/unit/test_rules.py`
- **Tests first:** `ThresholdRule("upper", 12.35).predict([12.35, 12.34]) == [True, False]`; lower `x ≤ t`; `BandRule("inside", a, b)` is `a ≤ x ≤ b`; `"outside"` is `x < a or x > b`; NaN input → False for every form (N35); `.text("distance_m")` → `distance_m ≥ 12.35`, `0.5 ≤ road_angle_deg ≤ 2.1`, `x < a or x > b`; threshold printed with the fewest digits that still fall strictly between the adjacent unique values (12.3 | 12.4 → `12.35`; 1e300 neighbours print in scientific notation and round-trip to a separating value); `t = +inf` prints `never true`, `−inf` `always true`; Hypothesis: the printed threshold parsed back gives identical predictions on the data.
- **Done when:** `uv run pytest tests/unit/test_rules.py -q`
- **Depends:** M3-T01

### [x] M3-T11 Band search
- **Spec:** REQ-5.1-08, REQ-5.1-09, S7 (single-seed)
- **Files:** `ecw/core/band.py`, `tests/unit/test_band.py`, `tests/property/test_band_front.py`
- **Tests first:** brute force on 30 random small datasets (≤ 40 unique values): every (a, b) pair's (FPR, TPR) computed by a naive double loop in the test; the returned front equals the upper Pareto front of those points; ≤ 2,000 unique values → all midpoints are candidates; 2,001 unique → exactly 200 quantile-nearest midpoints plus ±inf; every front point's counts equal `BandRule.predict` counts; shipped D04 → Youden band edges within 0.25 of ±0.860 and J within 0.05 of 0.582 (loose single-seed sanity; calibrated tolerance in M4-T12); property: front FPR strictly increasing and TPR strictly increasing; contains (0,0) and (1,1).
- **Notes:** `band_front(x, y, mode: Literal["inside","outside"]) -> BandFront(a, b, tp, fp, P, N)`. Counts for all pairs from cumulative class counts (outer difference); outside = complement of inside.
- **Done when:** `uv run pytest tests/unit/test_band.py tests/property/test_band_front.py -q`
- **Depends:** M3-T10

### [ ] M3-T12 Criterion framework
- **Spec:** REQ-5.3-12 (engine half), N13, N14
- **Files:** `ecw/core/criteria.py`, `tests/unit/criteria/test_framework.py`
- **Tests first:** `ConfusionPoints` built from a `Curve`, a `BandFront` or raw arrays expose the same fields; `choose(points, spec)` returns `Choice(index, value, feasible, nearest_achievable, criterion, params)`; tie-break order (best value → lower FPR → higher TPR → more conservative threshold) verified on a hand-made 5-point set with exact ties; unknown criterion name raises with the list of valid names; registering a new criterion requires only one decorated function (used by the developer guide).
- **Done when:** `uv run pytest tests/unit/criteria/test_framework.py -q`
- **Depends:** M3-T06

### [ ] M3-T13 Youden, closest-to-(0,1), balanced accuracy
- **Spec:** REQ-5.3-01, REQ-5.3-02, REQ-5.3-10, S4 (single-seed)
- **Files:** `ecw/core/criteria.py`, `tests/unit/criteria/test_balanced.py`
- **Tests first:** on a hand-made 6-point ROC the chosen indices equal brute-force argmax/argmin computed in the test; balanced accuracy picks the same index as Youden on 200 random datasets; shipped D01 Youden threshold within 0.3 of 2.0; perfect separation (E5) → threshold strictly between max(neg) and min(pos), J = 1.
- **Done when:** `uv run pytest tests/unit/criteria/test_balanced.py -q`
- **Depends:** M3-T12

### [ ] M3-T14 Target FPR, target TPR, unmet constraints
- **Spec:** REQ-5.3-03, REQ-5.3-04, REQ-5.3-13, P9, E13
- **Files:** `ecw/core/criteria.py`, `tests/unit/criteria/test_targets.py`, `tests/property/test_target_fpr.py`
- **Tests first:** P9 (Hypothesis, α ∈ (0, 1)): chosen FPR ≤ α; no other grid threshold has FPR ≤ α and higher TPR; target TPR β: chosen TPR ≥ β and no other threshold has TPR ≥ β and lower FPR; E13 — 50 negatives, α = 0.001, smallest non-zero FPR is 0.02: `feasible is False`, applied point is the trivial one (FPR = 0, TPR = 0), `nearest_achievable` is the FPR = 0.02 point, message `No threshold reaches FPR ≤ 0.1%. The nearest achievable is 2.0%.`; a feature whose top-scored rows are all positive is feasible at α = 0.001 with TPR > 0; α = 1 picks TPR = 1.
- **Done when:** `uv run pytest tests/unit/criteria/test_targets.py tests/property/test_target_fpr.py -q`
- **Depends:** M3-T12

### [ ] M3-T15 Target precision, max Fβ, max MCC
- **Spec:** REQ-5.3-05, REQ-5.3-06, REQ-5.3-09
- **Files:** `ecw/core/criteria.py`, `tests/unit/criteria/test_scores.py`
- **Tests first:** target precision p = 0.9 picks the max-TPR point among points with precision ≥ 0.9 (brute force in test); with `prevalence=0.01` precision is recomputed as `π·TPR / (π·TPR + (1−π)·FPR)` before the constraint; unreachable p → `feasible False` + nearest (highest-precision non-trivial point); Fβ for β ∈ {0.5, 1, 2} equals brute-force argmax and its value equals `fbeta_score` of the resulting predictions; MCC equals brute-force argmax and `matthews_corrcoef`; points with undefined score are never chosen.
- **Done when:** `uv run pytest tests/unit/criteria/test_scores.py -q`
- **Depends:** M3-T12

### [ ] M3-T16 Min expected cost, equal error rate
- **Spec:** REQ-5.3-07, REQ-5.3-08
- **Files:** `ecw/core/criteria.py`, `tests/unit/criteria/test_cost_eer.py`
- **Tests first:** data prevalence: minimizes `c_FP·FP + c_FN·FN` (brute force); `c_FP = c_FN` gives the max-accuracy point; deployment prevalence π: minimizes `c_FP·(1−π)·FPR + c_FN·π·FNR`; with π equal to the data prevalence both forms choose the same point; negative or zero costs raise; EER picks the point minimizing `|FPR − FNR|`, and on analytic equal-variance data (n = 20,000, d′ = 2) FPR within 0.02 of 1 − Φ(1).
- **Done when:** `uv run pytest tests/unit/criteria/test_cost_eer.py -q`
- **Depends:** M3-T12

### [ ] M3-T17 Manual threshold, snapping and stepping
- **Spec:** REQ-5.3-11, REQ-5.4-06, REQ-5.4-07
- **Files:** `ecw/core/criteria.py`, `tests/unit/criteria/test_manual.py`
- **Tests first:** `snap(curve, 12.31)` returns the nearest grid threshold and its index; values beyond the data snap to ±inf endpoints; `step(curve, index, +1)` / `−1` / `±10` clamp at the ends; `reset_to_criterion` returns the stored computed choice; manual band snaps each edge independently and keeps `a ≤ b`.
- **Done when:** `uv run pytest tests/unit/criteria/test_manual.py -q`
- **Depends:** M3-T12, M3-T11

### [ ] M3-T18 Deployment prevalence
- **Spec:** REQ-5.2-06, REQ-6.4-05, REQ-6.3-16
- **Files:** `ecw/core/metrics.py`, `tests/unit/test_prevalence.py`
- **Tests first:** `adjust_for_prevalence(tpr=0.91, fpr=0.023, pi=0.01)` → precision `0.0091 / (0.0091 + 0.02277)`, NPV by the analogous formula (exact fractions, 1e-15); π equal to the data prevalence reproduces in-data precision and NPV; π ∉ (0, 1) raises; result carries both in-data and deployment values; `prevalence_mismatch(data=0.15, deploy=0.05)` → True (factor > 2), `(0.15, 0.08)` → False.
- **Done when:** `uv run pytest tests/unit/test_prevalence.py -q`
- **Depends:** M3-T06

### [ ] M3-T19 Criterion properties P8, P10
- **Spec:** P8, P10
- **Files:** `tests/property/test_criteria_properties.py`
- **Tests first:** P10 — for every registered criterion and Hypothesis data, the chosen (FPR, TPR) is a member of the ROC point set (or of the band front in band mode); P8 — for strictly increasing g ∈ {affine with positive slope, `exp`, cube}, the criterion chooses the same index on `g(x)` and the chosen threshold lies strictly between `g(lower neighbour)` and `g(upper neighbour)`.
- **Done when:** `uv run pytest tests/property/test_criteria_properties.py -q`
- **Depends:** M3-T13..T17

### [ ] M3-T20 Feature ranking
- **Spec:** REQ-5.5-01 (engine half), REQ-5.1-07
- **Files:** `ecw/core/ranking.py`, `tests/unit/test_ranking.py`
- **Tests first:** shipped D02 ranking order equals the d′ order for the five informative features; each row has `feature, direction, auc_corrected, pauc, ks, tpr_at_target_fpr, youden_j, youden_threshold, missing_pct, sparkline` (two 20-bin histograms with shared edges); `target_fpr=None` uses α = 0.1 and reports it in `target_fpr_used` (N17); V9 features have `excluded: true` and sort last; values equal the single-feature functions called directly.
- **Notes:** `rank_features(dataset, part_mask, *, target_fpr=None, pauc_alpha=0.1) -> list[RankRow]`. CI column added in M4-T11.
- **Done when:** `uv run pytest tests/unit/test_ranking.py -q`
- **Depends:** M3-T04, M3-T09, M3-T13, M3-T14

### [ ] M3-T21 Contextual warnings
- **Spec:** REQ-6.4-01, REQ-6.4-03, REQ-6.4-05
- **Files:** `ecw/core/warnings.py`, `tests/unit/test_warnings.py`
- **Tests first:** fewer than 30 positives → `small_counts` with text `These numbers are uncertain; the 95% range for TPR is 0.74–0.97.` (range passed in); exactly 30 → none; threshold chosen and evaluated on the same rows → `in_sample` with the spec's sentence; prevalence mismatch → `prevalence_mismatch` and both precisions attached; each warning has a stable `key`, `severity`, `text`, `attaches_to` (metric or panel).
- **Notes:** `auc_ci_wide` is added in M4-T11, `test_reused` in M5-T10; this module is the registry.
- **Done when:** `uv run pytest tests/unit/test_warnings.py -q`
- **Depends:** M3-T18

### [ ] M3-T22 Profile AUC/KS, constant and degenerate features
- **Spec:** REQ-4-14, E4, E5 (threshold half), review focus 1
- **Files:** `ecw/core/profile.py`, `ecw/core/ranking.py`, `tests/unit/test_degenerate_features.py`
- **Tests first:** profile table has `auc_corrected` and `ks` equal to the single-feature functions; constant feature → AUC exactly 0.5, V9 present, excluded from ranking (E4); feature with all values missing, or missing for a whole class → `unavailable` with message `No values for false events after handling choices`, no exception, excluded from ranking (review focus 1); perfectly separated feature → AUC 1.0 and threshold between the classes (E5).
- **Done when:** `uv run pytest tests/unit/test_degenerate_features.py -q` and `nox -s fast` passes with the `ecw.core` coverage gate switched on
- **Depends:** M3-T20, M2-T12

### [ ] M3-T23 Latency smoke for ranking and curves
- **Spec:** REQ-15-02 (early check)
- **Files:** `tests/perf/test_engine_smoke.py`
- **Tests first:** (`perf`) ranking 40 features × 10,000 rows (D17 model, n = 10,000) ≤ 1 s; `confusion_curve` + all criteria on 100,000 rows ≤ 300 ms. Timings are best of 5.
- **Done when:** `uv run pytest tests/perf/test_engine_smoke.py -q -m perf`
- **Depends:** M3-T20

---

## M4 — Uncertainty (§9.1–9.2)

### [ ] M4-T01 DeLong variance
- **Spec:** REQ-9.1-01, R5 (variance)
- **Files:** `ecw/core/ci.py`, `tests/reference/delong_reference.py`, `tests/reference/test_delong.py`
- **Tests first:** R5 — equals the reference to 1e-6 (actual agreement expected ~1e-12) on 200 random datasets incl. heavy ties and unbalanced classes; hand-worked case pos = [3, 4], neg = [1, 3.5]: AUC = 0.75, V10 = [0.5, 1.0], V01 = [1.0, 0.5], variance = var(V10)/2 + var(V01)/2 = 0.125 (computed in the test from the definitions); perfect separation → variance 0; a class with one member → NaN variance and a `small_counts` flag, no exception.
- **Notes:** Production code uses the midrank algorithm (Sun & Xu 2014), O(n log n). The reference in `tests/reference/delong_reference.py` is an independent O(n₊·n₋) implementation of the structural components ψ from DeLong et al. (1988). Published-example fixture from pROC is an open item (N54).
- **Done when:** `uv run pytest tests/reference/test_delong.py -q`
- **Depends:** M3-T03

### [ ] M4-T02 AUC confidence interval; S1, S2
- **Spec:** REQ-9.1-01, REQ-9-01, S1, S2
- **Files:** `ecw/core/ci.py`, `tests/unit/test_auc_ci.py`, `tests/statistical/test_s01_s02.py`
- **Tests first:** unit — CI = AUC ± z₀.₉₇₅·SE clipped to [0, 1]; contains the estimate; S1 (`statistical`) — D02, 500 replications: each feature's AUC within 3 × DeLong SE of Φ(d′/√2) in ≥ 99%; S2 — 95% CI covers the analytical AUC with coverage ∈ [0.93, 0.97] for D02 (six features) and D16.
- **Notes:** If S2 fails, run 5,000 replications to estimate the true coverage, then stop and report (risk R2). No change to the band or the method without approval.
- **Done when:** `uv run pytest tests/unit/test_auc_ci.py -q && uv run pytest tests/statistical/test_s01_s02.py -q -m statistical`
- **Depends:** M4-T01, M1-T03, M1-T08

### [ ] M4-T03 Paired DeLong test
- **Spec:** REQ-9.1-02, R5 (paired)
- **Files:** `ecw/core/ci.py`, `tests/reference/test_delong_paired.py`
- **Tests first:** covariance, z and two-sided p equal the reference implementation (1e-6) on 200 random pairs with correlation ∈ {0, 0.5, 0.95}; identical scores → ΔAUC = 0, p = 1 (variance 0 handled without division warning); swapping the two scores negates Δ and z and keeps p; under the null (two independent equal-d′ features, 500 replications, `statistical`) the rejection rate at 0.05 is in [0.03, 0.07].
- **Notes:** `delong_paired(y, s1, s2) -> PairedResult(delta, se, z, p, ci)`. Scores must be direction-corrected by the caller.
- **Done when:** `uv run pytest tests/reference/test_delong_paired.py -q`
- **Depends:** M4-T01

### [ ] M4-T04 Wilson intervals
- **Spec:** REQ-9.1-03, R6
- **Files:** `ecw/core/ci.py`, `tests/reference/test_wilson.py`
- **Tests first:** R6 — equals `proportion_confint(k, n, method="wilson")` to 1e-10 for all 0 ≤ k ≤ n ≤ 60 and 200 random (k, n) up to 1e6; n = 0 → (NaN, NaN); vectorized over arrays; `metric_cis(tp, fp, fn, tn)` returns Wilson CIs for TPR, FNR, FPR, TNR, precision, NPV, accuracy with the right (k, n) pairs (checked on the 91/9/23/977 example).
- **Done when:** `uv run pytest tests/reference/test_wilson.py -q`
- **Depends:** M3-T06

### [ ] M4-T05 Bootstrap engine
- **Spec:** REQ-9.1-04 (engine), REQ-9.1-07, REQ-9.1-08, P11 (bootstrap), P14
- **Files:** `ecw/core/bootstrap.py`, `tests/unit/test_bootstrap_engine.py`, `tests/property/test_bootstrap.py`
- **Tests first:** stratified — every resample has exactly n₊ positives and n₋ negatives; grouped — resample weights are constant within a group and whole groups are drawn (ad-hoc fixture of 40 groups, N02); weights-based result equals an index-based resample of the same draw for AUC (1e-12); same seed → identical draws, different seed → different (P11); `cancel` event stops within one batch and raises `Cancelled`; progress callback reaches 1.0; P14 (Hypothesis, B = 200) — reported CI contains the point estimate for AUC, pAUC, F1, MCC, TPR@FPR; when the raw percentile interval excludes the estimate the result has `widened is True` (constructed case: TPR@FPR on 12 rows).
- **Notes:** `bootstrap(stat_fn, y, *, groups=None, B, seed, cancel=None, progress=None) -> BootResult(estimate, samples, ci, widened)`. Resamples are integer weight vectors (multinomial within class or over groups) so statistics run on the once-sorted data.
- **Done when:** `uv run pytest tests/unit/test_bootstrap_engine.py tests/property/test_bootstrap.py -q`
- **Depends:** M0-T06, M3-T04

### [ ] M4-T06 Fixed-threshold metric CIs; S3
- **Spec:** REQ-9.1-04 (F1, MCC), REQ-9-01, S3
- **Files:** `ecw/core/bootstrap.py`, `tests/unit/test_bootstrap_metrics.py`, `tests/statistical/test_s03.py`
- **Tests first:** unit — F1 and MCC CIs at a fixed threshold from the binomial shortcut (TP ~ Bin(P, TPR), FP ~ Bin(N, FPR)) agree with the generic weight bootstrap on the same data within Monte Carlo error (B = 2,000, CI ends within 0.01); grouped data falls back to the generic path; S3 (`statistical`) — D02 d′ = 1.5 at fixed t = 0.75: Wilson and bootstrap 95% CIs for TPR cover Φ(0.75) with coverage ∈ [0.93, 0.97] over 500 replications.
- **Done when:** `uv run pytest tests/unit/test_bootstrap_metrics.py -q && uv run pytest tests/statistical/test_s03.py -q -m statistical`
- **Depends:** M4-T05, M4-T04

### [ ] M4-T07 Bootstrap CIs for pAUC and TPR at target FPR
- **Spec:** REQ-9.1-04 (pAUC, TPR@FPR)
- **Files:** `ecw/core/bootstrap.py`, `tests/unit/test_bootstrap_curve_stats.py`
- **Tests first:** on equal-variance Gaussian data (n = 4,000, d′ = 2) the B = 2,000 CI for pAUC(0.1) contains the analytical pAUC (numerical integral in the test) and for TPR@FPR = 0.05 contains Φ(2 − Φ⁻¹(0.95)); B = 200 and B = 2,000 use the same seed stream prefix (first 200 samples identical); interval is deterministic for a seed.
- **Done when:** `uv run pytest tests/unit/test_bootstrap_curve_stats.py -q`
- **Depends:** M4-T05, M3-T14

### [ ] M4-T08 Threshold stability
- **Spec:** REQ-9.1-05, REQ-9.2-01, REQ-9.2-02
- **Files:** `ecw/core/stability.py`, `tests/unit/test_stability.py`, `tests/statistical/test_stability_verdict.py`, `scripts/calibrate_tolerances.py`
- **Tests first:** unit — returns the bootstrap thresholds, a histogram, the 95% threshold range and the resulting TPR and FPR ranges; each bootstrap threshold is a member of the original grid's value range; verdict text `Stable: 95% of resamples choose a threshold between 12.1 and 12.6` / `Unstable: thresholds range from 8 to 19; collect more data or use a coarser criterion.` (numbers formatted by `format_threshold`); band mode returns ranges for both edges; statistical — D02 d′ = 2 reads `stable` and D16 reads `unstable` in ≥ 95% of 200 replications each.
- **Notes:** `STABILITY_RATIO = 0.5` × Train std (N38); the calibration script reports the ratio's distribution for D02 and D16 and the value is frozen in DECISIONS.
- **Done when:** `uv run pytest tests/unit/test_stability.py -q && uv run pytest tests/statistical/test_stability_verdict.py -q -m statistical`
- **Depends:** M4-T05, M3-T19

### [ ] M4-T09 ROC confidence band
- **Spec:** REQ-9.1-06
- **Files:** `ecw/core/bootstrap.py`, `tests/unit/test_roc_band.py`
- **Tests first:** grid is exactly `linspace(0, 1, 101)`; lower ≤ interpolated empirical TPR ≤ upper at every grid point (after widening); lower and upper are both 1 at FPR = 1; each bound is non-decreasing in FPR; on Gaussian data (n = 2,000) the analytical ROC lies inside the pointwise band at ≥ 90 of 101 grid points.
- **Notes:** Vertical averaging: per resample, TPR is linearly interpolated at each grid FPR; band = pointwise 2.5/97.5 percentiles.
- **Done when:** `uv run pytest tests/unit/test_roc_band.py -q`
- **Depends:** M4-T05

### [ ] M4-T10 Paired bootstrap for differences
- **Spec:** REQ-8.6-02 (bootstrap half)
- **Files:** `ecw/core/bootstrap.py`, `tests/unit/test_bootstrap_paired.py`
- **Tests first:** `paired_bootstrap(stat, y, s1, s2, ...)` uses the same resample for both scores (delta of identical scores is exactly 0 in every sample, p = 1); for a clearly better score (d′ 2 vs 1, n = 2,000) the ΔTPR@FPR CI excludes 0 and p < 0.01; p-value is two-sided, `2·min(P(Δ* ≤ 0), P(Δ* ≥ 0))` clipped to [1/B, 1].
- **Done when:** `uv run pytest tests/unit/test_bootstrap_paired.py -q`
- **Depends:** M4-T07

### [ ] M4-T11 Ranking CIs, pairwise DeLong, AUC-CI warning
- **Spec:** REQ-5.5-01 (CI column), REQ-5.5-03, REQ-6.4-02
- **Files:** `ecw/core/ranking.py`, `ecw/core/warnings.py`, `tests/unit/test_ranking_ci.py`
- **Tests first:** every rank row has `auc_ci` equal to M4-T02's function; `pairwise_delong(top_k=5)` returns a symmetric k×k p-value matrix with NaN diagonal, entries equal `delong_paired` on direction-corrected scores restricted to rows where both features are present; CI width > 0.1 raises `auc_ci_wide`; width exactly 0.1 does not; shipped D16 raises it, shipped D02 d′ = 2 does not.
- **Done when:** `uv run pytest tests/unit/test_ranking_ci.py -q`
- **Depends:** M4-T02, M4-T03, M3-T20

### [ ] M4-T12 Tolerance calibration and single-feature statistical suite
- **Spec:** S4, S5, S6, S7, S13, S14, S17, prompt §5.4
- **Files:** `scripts/calibrate_tolerances.py`, `ecw/synth/data/*.truth.json` (`tolerances`), `tests/statistical/test_s04_s17.py`, `docs/DECISIONS.md`
- **Tests first:** (`statistical`, 500 replications unless stated) S4 — D02 Youden threshold `|t̂ − d′/2| ≤ tol` in ≥ 99%, tol from truth (provisional 0.15); S5 — D17 best feature: target FPR 1% chosen on a Train draw, realized FPR on a fresh 100,000-row draw ≤ 0.01 + 3·√(0.01·0.99/n₋,train) in ≥ 95%; S6 — D03 "lower" in 100%; S7 — D04 band edges within tol of ±0.860 and J within tol of 0.582 (provisional 0.10, 0.03); S13 — D11 empirical ROC inside the Campbell simultaneous 95% band of the analytical curve in ≥ 93% (N56); S14 — D12 AUC within 3 SE of the PMF value in ≥ 99% and ≥ 1 diagonal segment in every replication; S17 — D05 PR promoted, accuracy-trap note raised, AP within 3 SE of the truth AP in ≥ 99%.
- **Notes:** Calibration (N55): the script estimates each * statistic with independent NumPy/scikit-learn code over 500 replications, writes the 99th percentile of the absolute error to `truth.json` as the frozen tolerance, and fails if it exceeds 4 × the analytical SE. Record seeds, results and the frozen values in DECISIONS. If a calibrated tolerance is larger than the spec's provisional value, report it at the milestone summary.
- **Done when:** `uv run python scripts/calibrate_tolerances.py --check && uv run pytest tests/statistical/test_s04_s17.py -q -m statistical`
- **Depends:** M4-T08, M3-T11, M3-T14, M1-T13

### [ ] M4-T13 Bootstrap latency smoke
- **Spec:** REQ-15-05 (early check)
- **Files:** `tests/perf/test_bootstrap_smoke.py`
- **Tests first:** (`perf`) at 10,000 rows: B = 200 for pAUC + TPR@FPR + threshold + ROC band ≤ 2 s; B = 2,000 ≤ 20 s; cancel returns within 200 ms.
- **Done when:** `uv run pytest tests/perf/test_bootstrap_smoke.py -q -m perf`
- **Depends:** M4-T09

---

## M5 — Splits, checks, test lock (§7)

### [ ] M5-T01 Split model and proportions
- **Spec:** REQ-7.2-01 (model half), REQ-7.1-07
- **Files:** `ecw/core/split.py`, `tests/unit/split/test_model.py`
- **Tests first:** `SplitConfig(mode, train, validation, test, seed, k=None)` defaults to stratified 60/20/20; `from_dividers(0.62, 0.81)` snaps to 60/20/20; typed exact percentages (61/19/20) are kept unsnapped; proportions not summing to 100 or any part ≤ 0 raise with a message; `mode="time_ordered"` and `"manual"` raise `NotInThisVersion` (N03); config round-trips through JSON; `SplitResult.assignment` is an int8 array (0 train, 1 validation, 2 test) over dataset rows.
- **Done when:** `uv run pytest tests/unit/split/test_model.py -q`
- **Depends:** M0-T06, M2-T07

### [ ] M5-T02 Stratified and plain random splits
- **Spec:** REQ-7.1-01, REQ-7.1-02, P11, P12
- **Files:** `ecw/core/split.py`, `tests/property/test_split_random.py`
- **Tests first:** P12 (Hypothesis over n, prevalence, proportions) — each part's count of each class is within ±1 of `proportion × class size`, and part sizes sum to n; P11 — same seed identical assignment; different seeds differ (n ≥ 50); random mode: part sizes within ±1 of exact, class counts not constrained; every row assigned exactly once.
- **Notes:** Largest-remainder allocation per class, then a seeded permutation within class.
- **Done when:** `uv run pytest tests/property/test_split_random.py -q`
- **Depends:** M5-T01

### [ ] M5-T03 Grouped split
- **Spec:** REQ-7.1-03, P13
- **Files:** `ecw/core/split.py`, `tests/property/test_split_grouped.py`
- **Tests first:** P13 (Hypothesis: 6–80 groups of unequal size) — no group ID appears in two parts; requires a mapped group column, else raises `GroupColumnRequired`; with 60 equal-size groups, part row shares within 5 points of 60/20/20; group-level stratification: groups sorted into majority-positive / majority-negative strata, each stratum split proportionally (part prevalences within 30% relative of overall on a balanced fixture).
- **Done when:** `uv run pytest tests/property/test_split_grouped.py -q`
- **Depends:** M5-T02

### [ ] M5-T04 k-fold cross-validation
- **Spec:** REQ-7.1-06
- **Files:** `ecw/core/split.py`, `tests/unit/split/test_kfold.py`
- **Tests first:** folds partition Train ∪ Validation exactly; Test rows are in no fold; stratified: per-fold class counts within ±1 of `class size / k`; grouped: no group spans folds; `k < 2` or `k >` minority-class size raises; same seed same folds.
- **Notes:** `kfold(result: SplitResult, y, k, *, groups=None, seed) -> list[(fit_idx, holdout_idx)]`.
- **Done when:** `uv run pytest tests/unit/split/test_kfold.py -q`
- **Depends:** M5-T03

### [ ] M5-T05 Per-part summaries and histograms
- **Spec:** REQ-7.2-02, REQ-7.2-03
- **Files:** `ecw/core/split.py`, `tests/unit/split/test_summary.py`
- **Tests first:** per part: rows, positives, negatives, prevalence equal a hand count on a 20-row fixture; `part_histograms(feature)` returns class-conditional histograms for the three parts on one shared set of bin edges, counts summing to the part's class counts.
- **Done when:** `uv run pytest tests/unit/split/test_summary.py -q`
- **Depends:** M5-T02, M2-T13

### [ ] M5-T06 Checks: class counts, prevalence drift
- **Spec:** REQ-7.3-01, REQ-7.3-02
- **Files:** `ecw/core/split_checks.py`, `tests/unit/split/test_checks_counts.py`
- **Tests first:** a part with 29 positives → warn, 30 → pass, 4 → error (`blocks_fit is True`), 5 → warn; prevalence drift: overall 0.20, part 0.27 (35% relative) → warn, part 0.26 (30%) → pass; each check returns `CheckResult(key, status ∈ {pass, warn, error}, message, details)`.
- **Done when:** `uv run pytest tests/unit/split/test_checks_counts.py -q`
- **Depends:** M5-T05

### [ ] M5-T07 Checks: distribution drift, leakage, duplicates
- **Spec:** REQ-7.3-03, REQ-7.3-04, REQ-7.3-05
- **Files:** `ecw/core/split_checks.py`, `tests/unit/split/test_checks_drift.py`
- **Tests first:** KS p-values equal `scipy.stats.ks_2samp(train, test)`; Holm adjustment equals `statsmodels.stats.multitest.multipletests(method="holm")`; a feature shifted by 1 σ in Test is flagged, 39 unshifted features are not (seeded); group leakage check is skipped (status `not_applicable`) with no group column, warns listing leaked group IDs when a row split is used with groups mapped, passes for a grouped split; duplicate check counts identical feature vectors present in both Train and Test (NaN-aware).
- **Done when:** `uv run pytest tests/unit/split/test_checks_drift.py -q`
- **Depends:** M5-T06

### [ ] M5-T08 Test-set lock and evaluation log
- **Spec:** REQ-7.4-01, REQ-7.4-02, REQ-7.4-03, REQ-6.4-04
- **Files:** `ecw/core/testlock.py`, `ecw/core/warnings.py`, `tests/unit/test_testlock.py`
- **Tests first:** `TestLock.evaluate(config_name, config, evaluator, clock)` requires a non-empty name, appends `TestEvaluation(n, timestamp, config_name, config, split_version, results)` and returns results; `entries` is a tuple (immutable); after the first evaluation `count == 1` and `warning == "Repeated test evaluations bias the result. Use validation to compare options."`; a second evaluation raises the `test_reused` contextual warning on its results; evaluating the same named config twice logs two entries; there is no method that returns Test-part results without logging (asserted by enumerating the public API); serialization round-trip preserves order and timestamps.
- **Notes:** The clock is injected so tests and report snapshots are deterministic.
- **Done when:** `uv run pytest tests/unit/test_testlock.py -q`
- **Depends:** M5-T01, M3-T21

### [ ] M5-T09 Split versions
- **Spec:** REQ-7.4-04
- **Files:** `ecw/core/split.py`, `ecw/core/testlock.py`, `tests/unit/split/test_versions.py`
- **Tests first:** confirming a split creates version 1; changing it before any test evaluation replaces the active version's content and bumps the number; changing it after a test evaluation creates a new version and the earlier version, with its assignment and log entries, stays retrievable and unmodified; log entries carry their `split_version`; versions are append-only (no delete in the public API).
- **Done when:** `uv run pytest tests/unit/split/test_versions.py -q`
- **Depends:** M5-T08

### [ ] M5-T10 Data-part resolution per screen
- **Spec:** REQ-7-01, REQ-7.5-01..04, REQ-5.1-10 (validation half)
- **Files:** `ecw/core/parts.py`, `tests/unit/test_parts.py`
- **Tests first:** `resolve("profile")` → all rows, label `all data, descriptive only`; single feature without a split → all rows + `in_sample` warning; with a split → threshold chosen on Train, metrics returned for Train and Validation; band thresholds always carry Validation metrics when a split exists and an `unconfirmed_band` note when not; models → fit Train, tune Validation (or CV), Test only through `TestLock`; requesting `part="test"` through `resolve` for anything involving a threshold or model raises `TestLocked`.
- **Done when:** `uv run pytest tests/unit/test_parts.py -q`
- **Depends:** M5-T08

---

## M6 — Multi-feature models and export (§8)

Canonical objects: `LinearModel(terms: list[Term], intercept, threshold, direction)` where a `Term` is a coefficient times a product of one or two raw features (after their `Transform`); `RuleModel(op, clauses)` in disjunctive normal form. `score(model, X_raw) -> ndarray` sums terms left to right in a fixed order (N32).

### [ ] M6-T01 Standardization and imputation
- **Spec:** REQ-8.2-01, REQ-8.2-02
- **Files:** `ecw/core/preprocess.py`, `tests/unit/models/test_preprocess.py`
- **Tests first:** `fit(X_train)` stores mean, std (ddof = 0, as `StandardScaler`) and median from Train rows only — changing Validation/Test rows leaves the fitted parameters bit-identical; transform equals `sklearn.preprocessing.StandardScaler` + `SimpleImputer(strategy="median")` fitted on Train (1e-12); zero-variance column → scale 1 and a `constant_in_train` note; `missing_indicator=True` appends one 0/1 column per feature that has any Train missing value, named `<feature>__missing`.
- **Done when:** `uv run pytest tests/unit/models/test_preprocess.py -q`
- **Depends:** M5-T01

### [ ] M6-T02 Per-feature transforms
- **Spec:** REQ-8.2-03
- **Files:** `ecw/core/preprocess.py`, `tests/unit/models/test_transforms.py`
- **Tests first:** `log(x + c)` with c fixed at fit time; raises a clear error if `min(Train) + c ≤ 0`; signed square root `sign(x)·√|x|`; clipping at Train percentiles (p_lo, p_hi) computed on Train only and applied to all parts; each transform serializes to `{"kind", "params"}` and its `apply` equals the Python snippet's implementation on 1,000 values (1e-15); transforms are applied before imputation and standardization.
- **Done when:** `uv run pytest tests/unit/models/test_transforms.py -q`
- **Depends:** M6-T01

### [ ] M6-T03 Interaction and square terms
- **Spec:** REQ-8.2-04, REQ-8.1-05 (terms)
- **Files:** `ecw/core/preprocess.py`, `tests/unit/models/test_interactions.py`
- **Tests first:** terms are products of standardized columns (`z_i·z_j`), generated after standardization; `pairs="all"` on 4 features gives 6 pair terms; `pairs=[("a","b")]` gives one; `squares=True` adds `z_i²`; values equal `PolynomialFeatures(degree=2, include_bias=False)` on standardized input after column alignment (1e-12); term names are `a*b`, `a^2`.
- **Done when:** `uv run pytest tests/unit/models/test_interactions.py -q`
- **Depends:** M6-T01

### [ ] M6-T04 Logistic regression
- **Spec:** REQ-8.1-01, R7 (logistic), REQ-15-03 (early check)
- **Files:** `ecw/core/models/logistic.py`, `ecw/core/models/__init__.py` (family registry), `tests/reference/test_logistic.py`
- **Tests first:** R7 — standardized coefficients and intercept equal a scikit-learn pipeline built independently in the test (`StandardScaler` → `LogisticRegression` with the same penalty, C, class_weight, solver, tol, max_iter) to 1e-6 relative, for L2 (C ∈ {0.01, 1, 100}), L1, elastic net (l1_ratio 0.5), `class_weight="balanced"`, on D06, D07 and D17; L1 with small C yields exact zeros and reports the non-zero feature list; fit is deterministic for a seed; fit on 10,000 × 5 completes in ≤ 2 s (`perf`); bit-identical coefficients across two fresh processes.
- **Notes:** L2 → `lbfgs`; L1/elastic net → `saga` with seeded `random_state`; tolerances tight enough for 1e-9 repeatability (risk R5, measured here on both CI OSes).
- **Done when:** `uv run pytest tests/reference/test_logistic.py -q`
- **Depends:** M6-T01

### [ ] M6-T05 LDA
- **Spec:** REQ-8.1-02, R7 (LDA)
- **Files:** `ecw/core/models/lda.py`, `tests/reference/test_lda.py`
- **Tests first:** R7 — `w`, `b` equal `LinearDiscriminantAnalysis(solver="lsqr", shrinkage=s)` for s ∈ {`"auto"`, 0.0, 0.3} to 1e-6 relative on D06, D07, D17; on D07 the direction's cosine with (1, −0.8)/‖·‖ is ≥ 0.98 (single seed); score is the log-posterior-odds so a probability is available.
- **Done when:** `uv run pytest tests/reference/test_lda.py -q`
- **Depends:** M6-T01

### [ ] M6-T06 Deployable linear form in original units
- **Spec:** REQ-8.5-01, R8
- **Files:** `ecw/core/deploy.py`, `tests/reference/test_original_units.py`, `tests/property/test_deploy_linear.py`
- **Tests first:** R8 — scores from `score(to_deployable(fitted), X_raw)` equal the standardized scikit-learn pipeline's `decision_function` to 1e-9 on 10,000 rows (D17 model, n = 10,000) for plain LR, LDA, LR with interactions and squares, with median imputation and with a log transform; plain linear case: `w′ = w/σ`, `b′ = b − Σ wᵢμᵢ/σᵢ` asserted on a 2-feature hand example (μ = (10, −2), σ = (2, 0.5), w = (1, 3), b = 0.5 → w′ = (0.5, 6), b′ = 0.5 − 5 + 12 = 7.5); interaction expansion: `v·z_i·z_j` expands to four raw-unit terms whose sum matches (property test, 1e-9 relative); missing-indicator and imputation appear in the deployable definition.
- **Done when:** `uv run pytest tests/reference/test_original_units.py tests/property/test_deploy_linear.py -q`
- **Depends:** M6-T03, M6-T04, M6-T05

### [ ] M6-T07 Separation and collinearity warnings
- **Spec:** E5 (model half), V12 (model link), S10 (warning half)
- **Files:** `ecw/core/models/diagnostics.py`, `tests/unit/models/test_diagnostics.py`
- **Tests first:** perfectly separable Train data → fit converges (regularized), result carries `perfect_separation` with text `The classes are perfectly separated on Train; coefficients are limited only by regularization.` (E5); D08 features (f1, f2) → `collinear_features` naming the pair and its correlation; D06 features → no collinearity warning; unregularized request (C = ∞) on separable data is refused with a suggested action.
- **Done when:** `uv run pytest tests/unit/models/test_diagnostics.py -q`
- **Depends:** M6-T04

### [ ] M6-T08 Hyperparameter selection
- **Spec:** REQ-8.4-01
- **Files:** `ecw/core/models/tuning.py`, `tests/unit/models/test_tuning.py`
- **Tests first:** default grid is 13 log-spaced C values 1e-3…1e3 (N37); selection metric is pAUC at `target_fpr` when set, else AUC; the chosen C equals the argmax of validation scores computed directly in the test with scikit-learn; ties → the more regularized model; with `cv=k` the score is the mean over folds from `kfold` and Test rows are never passed to `fit` or `score` (asserted with a spy on row indices); returns the full grid of scores for display.
- **Done when:** `uv run pytest tests/unit/models/test_tuning.py -q`
- **Depends:** M6-T04, M5-T04

### [ ] M6-T09 Model threshold on validation, frozen
- **Spec:** REQ-8-01, REQ-8.4-02
- **Files:** `ecw/core/models/fitted.py`, `tests/unit/models/test_model_threshold.py`
- **Tests first:** the threshold equals `criteria.choose` applied to the deployable-form Validation scores for each of Youden, target FPR 5%, min cost; with CV it is chosen on pooled out-of-fold scores and the final model is refit on Train ∪ Validation (N29); after `freeze()`, changing the active criterion does not change the model's threshold and a new `FittedModel` must be created; the frozen model records criterion, parameters, split version, seed.
- **Done when:** `uv run pytest tests/unit/models/test_model_threshold.py -q`
- **Depends:** M6-T06, M6-T08, M3-T19

### [ ] M6-T10 Decision tree to rules
- **Spec:** REQ-8.1-04, S11 (tree, single-seed), S12 (tree, single-seed)
- **Files:** `ecw/core/models/tree.py`, `ecw/core/tree_rules.py`, `tests/unit/models/test_tree.py`
- **Tests first:** depth limited to 1–4 (0 or 5 raises); `min_leaf` and class weights passed through; the extracted DNF's float64 predictions equal `tree.predict` on Train for all rows not within float32 rounding of a split, and ECW's leaf statistics are recomputed from its own evaluator (N33); a rule list for depth 2 has at most 4 clauses, each an AND of ≤ 2 conditions; adjacent leaves with the same class are merged (`x<5 AND y<2 OR x<5 AND y≥2` → `x<5`); shipped D09 depth-2 tree → an AND clause with `distance_m` threshold within 3 of 20 and `angle_deg` within 1 of 2; shipped D10 depth-2 tree Validation AUC > 0.85; NaN → imputed with Train median before evaluation, stated in the definition.
- **Done when:** `uv run pytest tests/unit/models/test_tree.py -q`
- **Depends:** M6-T01

### [ ] M6-T11 Two-feature rule search
- **Spec:** REQ-8.1-03, REQ-8.4-03, S11 (rule, single-seed)
- **Files:** `ecw/core/rulesearch.py`, `tests/unit/models/test_rulesearch.py`
- **Tests first:** brute force on a small case (2 features, 8-quantile grid, 200 rows): for every (direction pair, AND/OR, t_i, t_j) the counts from the search equal counts from evaluating the rule row by row in the test; the grid has 50 quantile thresholds per feature computed on Train; candidates are ranked by the active criterion via `ConfusionPoints` (target FPR 5% and Youden both tested against brute force); exactly the top 20 are re-scored on Validation and returned with Train and Validation metrics; `pairs="all"` over 6 features evaluates 15 pairs; progress callback and cancel work; shipped D09 top rule is `distance_m < t1 AND angle_deg > t2` with t1 within 3 of 20, t2 within 1 of 2.
- **Notes:** Per pair, a 51 × 51 class-count table and its 2-D cumulative sums give AND counts for every threshold pair and direction; OR by inclusion–exclusion. Missing value → condition false.
- **Done when:** `uv run pytest tests/unit/models/test_rulesearch.py -q`
- **Depends:** M3-T12, M5-T10

### [ ] M6-T12 Rule text
- **Spec:** REQ-8.5-03
- **Files:** `ecw/core/rules.py`, `tests/unit/models/test_rule_text.py`
- **Tests first:** `RuleModel.text()` → `IF distance_m < 18.2 AND road_angle_deg > 2.1 THEN true` (exact string from §8.5 for those inputs); OR of two clauses uses parentheses: `IF (a < 1 AND b > 2) OR (c ≥ 3) THEN true`; thresholds use `format_threshold`; parsing the text back (`RuleModel.parse`) gives an equal model.
- **Done when:** `uv run pytest tests/unit/models/test_rule_text.py -q`
- **Depends:** M6-T10, M6-T11

### [ ] M6-T13 Feature selection: manual order and max features
- **Spec:** REQ-8.3-01, REQ-8.3-04
- **Files:** `ecw/core/selection.py`, `tests/unit/models/test_selection_manual.py`
- **Tests first:** candidate list is sorted by Train direction-corrected AUC, V9 features excluded; `max_features` defaults to 5; selecting a 6th feature raises `TooManyFeatures(limit=5)`; raising the limit allows it; the limit is enforced for L1 path and stepwise too (asserted in their tasks via the same guard).
- **Done when:** `uv run pytest tests/unit/models/test_selection_manual.py -q`
- **Depends:** M3-T20

### [ ] M6-T14 L1 regularization path
- **Spec:** REQ-8.3-02
- **Files:** `ecw/core/selection.py`, `tests/unit/models/test_l1_path.py`
- **Tests first:** path over 30 log-spaced C values returns per step: C, non-zero features, Validation AUC and pAUC; the non-zero set at each C equals a direct scikit-learn L1 fit at that C; number of non-zero features is non-decreasing in C on D17 (single seed; ties allowed); on D06 the three informative features enter before any noise feature added to the fixture; steps with more than `max_features` non-zeros are marked `over_limit` and not selectable.
- **Done when:** `uv run pytest tests/unit/models/test_l1_path.py -q`
- **Depends:** M6-T04, M6-T13

### [ ] M6-T15 Forward stepwise selection
- **Spec:** REQ-8.3-03
- **Files:** `ecw/core/selection.py`, `tests/unit/models/test_stepwise.py`
- **Tests first:** each step adds the feature with the largest Validation gain in the selection metric (verified against a brute-force loop in the test on 6 features); stops when the best gain < 0.005 and reports `stopped: "gain_below_0.005"`; stops at `max_features` with `stopped: "max_features"`; on D06 + 3 noise features selects exactly f1, f2, f3 (single seed); the returned trace lists the gain per step.
- **Done when:** `uv run pytest tests/unit/models/test_stepwise.py -q`
- **Depends:** M6-T08, M6-T13

### [ ] M6-T16 Coefficient rounding
- **Spec:** REQ-8.5-02, E14
- **Files:** `ecw/core/deploy.py`, `tests/unit/models/test_rounding.py`
- **Tests first:** `round_sig(0.012345, 3) == 0.0123`, `round_sig(-98765, 1) == -100000`, `round_sig(0, 3) == 0`; default k = 3; fixed-point grid `2^-8` rounds each coefficient to the nearest multiple; `round_model` returns the rounded model plus a metric-change table (AUC, TPR, FPR, J at the frozen threshold: before, after, Δ) computed by re-evaluating on Validation; E14 — rounding to 1 significant digit shows non-zero Δ on D06 and the export of that model contains the rounded values, not the originals; the threshold is rounded with the same rule and never across an adjacent score value without reporting it.
- **Done when:** `uv run pytest tests/unit/models/test_rounding.py -q`
- **Depends:** M6-T09

### [ ] M6-T17 JSON export
- **Spec:** REQ-8.5-04, REQ-11.1-03 (definition half)
- **Files:** `ecw/core/export/json_def.py`, `ecw/core/export/schema.json`, `ecw/core/export/__init__.py` (exporter registry), `tests/unit/export/test_json.py`
- **Tests first:** output validates against `schema.json`; contains `schema_version`, `kind` (`threshold`, `band`, `linear`, `rules`), feature names, transforms, coefficients or rules, threshold, direction, criterion + parameters, split version, seed, data SHA-256, Validation metrics with CIs, missing-value policy, ECW version; a single-feature threshold and a band export in the same schema; `load(dump(model))` gives a model with identical scores on 1,000 rows (exact equality); floats are written with `repr` precision; exporters are discovered through the registry (a dummy exporter registered in the test appears in `available_formats()`).
- **Notes:** The schema is the contract that open question 3 may extend. Changing it after approval is a stop-and-ask.
- **Done when:** `uv run pytest tests/unit/export/test_json.py -q`
- **Depends:** M6-T16, M6-T12

### [ ] M6-T18 Python snippet
- **Spec:** REQ-8.5-05, R9 (Python)
- **Files:** `ecw/core/export/python_snippet.py`, `tests/reference/test_python_snippet.py`
- **Tests first:** R9 — the generated source is written to a temp file inside the test's tmp dir, imported in a fresh subprocess with only the standard library available, and run on 10,000 rows: labels identical to engine predictions, scores within 1e-9, for a threshold, a band, LR, LR with interactions + log transform + imputation, a tree rule list and a two-feature rule; NaN inputs follow the documented policy; the snippet is generated from the JSON alone (`generate(json_def)`), contains the JSON's hash in a comment, and passes `ast.parse` and `ruff`.
- **Done when:** `uv run pytest tests/reference/test_python_snippet.py -q`
- **Depends:** M6-T17

### [ ] M6-T19 Baseline and comparison table
- **Spec:** REQ-8.6-01, REQ-8.6-02, REQ-8.6-03 (data)
- **Files:** `ecw/core/compare.py`, `tests/unit/models/test_compare.py`
- **Tests first:** baseline is the feature with the highest Train direction-corrected AUC (N36), overridable; rows: baseline + each fitted model with AUC [CI], pAUC, TPR at target FPR, Δ vs baseline, paired p (DeLong for AUC; paired bootstrap for pAUC and TPR) on Validation; values equal the M4 functions called directly; Test columns are absent until that named configuration has a test-log entry, then present and equal to the logged results; ROC overlay data for baseline and models is included; rule models (no continuous score) report TPR/FPR at their operating point and `n/a` for AUC-based cells.
- **Done when:** `uv run pytest tests/unit/models/test_compare.py -q`
- **Depends:** M6-T09, M4-T10, M5-T08

### [ ] M6-T20 Verdict sentence
- **Spec:** REQ-8.6-04
- **Files:** `ecw/core/compare.py`, `tests/unit/models/test_verdict.py`
- **Tests first:** ΔTPR = 0.06, CI [0.02, 0.10], 3 features → exactly `The 3-feature model catches 6 more true events per 100 at the same false-alarm rate (95% CI: 2 to 10).`; CI spanning 0 → `The 2-feature model shows no significant gain over the best single feature (95% CI: −3 to 4 true events per 100).`; negative gain → `… catches 4 fewer …`; singular/plural (`1 more true event`); on shipped D08 the verdict is the "no significant gain" form.
- **Done when:** `uv run pytest tests/unit/models/test_verdict.py -q`
- **Depends:** M6-T19

### [ ] M6-T21 Two-feature view data and manual boundary
- **Spec:** REQ-8.7-01, REQ-8.7-02, REQ-8.7-03
- **Files:** `ecw/core/twofeature.py`, `tests/unit/models/test_twofeature.py`
- **Tests first:** linear model on two features → boundary segment endpoints clipped to the plot range satisfy `score == threshold` (1e-9); rules/trees → rectangles covering the positive region, whose union agrees with model predictions on a 50 × 50 grid; other features of a > 2-feature model are held at their Train median and that is stated in the result; n ≤ 5,000 → points returned; n > 5,000 → per-class density grid (64 × 64) and contour levels, no raw points; `manual_line(p1, p2, positive_side)` produces a `LinearModel` whose boundary passes through both points and which is evaluated like any model; `manual_rule(t_i, t_j, …)` likewise.
- **Done when:** `uv run pytest tests/unit/models/test_twofeature.py -q`
- **Depends:** M6-T09, M6-T11

### [ ] M6-T22 Log loss and Brier score
- **Spec:** REQ-6.3-17
- **Files:** `ecw/core/metrics.py`, `tests/reference/test_proba_metrics.py`
- **Tests first:** equal `sklearn.metrics.log_loss` and `brier_score_loss` to 1e-12 on LR probabilities; probabilities clipped to [1e-15, 1 − 1e-15]; reported only for probabilistic models (LR, LDA, tree) and `not applicable` for rules and single thresholds.
- **Done when:** `uv run pytest tests/reference/test_proba_metrics.py -q`
- **Depends:** M6-T04

### [ ] M6-T23 Model statistical suite
- **Spec:** S8, S9, S10, S11, S12
- **Files:** `tests/statistical/test_s08_s12.py`, `scripts/calibrate_tolerances.py`, `ecw/synth/data/*.truth.json`
- **Tests first:** (`statistical`, 500 replications; tree/rule checks 200) S8 — D06: cosine(w, (1,1,1)) ≥ 0.99 and Validation AUC within tol of 0.890 (provisional 0.015) in ≥ 99%; S9 — D07: w₂/w₁ within tol of −0.8 (0.10) and AUC within tol of 0.881 (0.015); S10 — D08: paired DeLong p > 0.05 in ≥ 90% and the collinearity warning in 100%; S11 — D09: depth-2 tree and rule search both give an AND structure with distance threshold within ±1.5 of 20 and angle within ±0.5 of 2 (pass rate reported; required ≥ 95%); S12 — D10: linear AUC < 0.55, depth-2 tree AUC > 0.90 and x1·x2 model AUC > 0.90 in ≥ 99%.
- **Notes:** * tolerances calibrated as in M4-T12 with scikit-learn estimators as the independent reference. S12 is a known spec risk: on XOR the first greedy CART split has almost no impurity gain, so it can land far from 0 and a depth-2 tree may not reach AUC 0.90 even though a perfect 4-leaf tree would score about 0.95. This is measured as soon as M6-T10 exists (200 replications with plain scikit-learn). If the pass rate is below 99%, stop and report with the evidence; the criterion is not relaxed and the tree is not special-cased without approval.
- **Done when:** `uv run pytest tests/statistical/test_s08_s12.py -q -m statistical`
- **Depends:** M6-T05, M6-T10, M6-T11, M6-T19, M6-T07

### [ ] M6-T24 Rule-search latency smoke
- **Spec:** REQ-15-04 (early check)
- **Files:** `tests/perf/test_models_smoke.py`
- **Tests first:** (`perf`) rule search over all 780 pairs of 40 features at 10,000 rows ≤ 30 s, with progress events at least every second; depth-4 tree fit ≤ 1 s.
- **Done when:** `uv run pytest tests/perf/test_models_smoke.py -q -m perf`
- **Depends:** M6-T11

---

## M7 — Error table and slices (§9.3–9.4)

### [ ] M7-T01 Error table
- **Spec:** REQ-9.3-01, REQ-9.3-02, REQ-9.3-03
- **Files:** `ecw/core/errors.py`, `tests/unit/test_error_table.py`
- **Tests first:** on a 12-row hand fixture with a known threshold: tab `fp` and `fn` contain exactly the expected row IDs; `near` contains rows with `|score − t| ≤ δ` (δ default 0.25 Train-std, N39) whether right or wrong; `all` contains every row; columns: `row_id` (file row number), `label`, `prediction`, `score`, `margin`, `margin_train_std`, every feature, metadata columns when mapped; sorted by `|margin|` descending; band rules use distance to the nearest edge; requesting the Test part without a logged evaluation of that configuration raises `TestLocked`.
- **Done when:** `uv run pytest tests/unit/test_error_table.py -q`
- **Depends:** M5-T10, M6-T09

### [ ] M7-T02 Per-event contributions
- **Spec:** REQ-9.3-04
- **Files:** `ecw/core/errors.py`, `tests/unit/test_contributions.py`
- **Tests first:** for a linear model, contributions `w′ᵢ·(xᵢ − μᵢ)` per term sum to `score − score(μ)` (1e-9); interaction terms appear as their own bars; imputed values contribute 0 and are marked `imputed`; non-linear models return `None`.
- **Done when:** `uv run pytest tests/unit/test_contributions.py -q`
- **Depends:** M7-T01

### [ ] M7-T03 Error table CSV export
- **Spec:** REQ-9.3-05
- **Files:** `ecw/core/errors.py`, `tests/unit/test_error_csv.py`
- **Tests first:** CSV has a header and one line per row of the chosen tab; `row_id` values match the source file's row numbers (looked up in the original CSV by line number in the test); floats written with `repr` precision; cells starting with `= + - @` in string columns are prefixed with `'` (formula-injection guard); UTF-8 with BOM so Excel opens it correctly.
- **Done when:** `uv run pytest tests/unit/test_error_csv.py -q`
- **Depends:** M7-T01

### [ ] M7-T04 Feature-quantile slices
- **Spec:** REQ-9.4-02, REQ-9.4-03
- **Files:** `ecw/core/slices.py`, `tests/unit/test_slices.py`
- **Tests first:** ten slices at the deciles of the chosen feature (ties keep equal values in one slice; fewer slices reported if deciles coincide); per slice: range label (`distance_m 40.1–48.7`), n, prevalence, TPR and FPR with Wilson CIs equal to M4-T04; TPR flagged when the CI's upper bound is below the overall TPR, FPR flagged when the lower bound is above the overall FPR (N40); a slice with < 20 positives or < 20 negatives is `greyed: true` and never flagged; flagged slices sort first; a `SliceProvider` protocol is used so metadata slices (v2) can be added without changing callers; fixture where true events with `distance > 40` are mostly missed → that decile is flagged.
- **Done when:** `uv run pytest tests/unit/test_slices.py -q`
- **Depends:** M4-T04, M7-T01

---

## M8 — API, sessions, state (§3, §10.4)

All routes live under `/api`. Tests use FastAPI's `TestClient` with `ECW_HOME` pointed at a tmp dir and the network guard active.

### [ ] M8-T01 App factory and security middleware
- **Spec:** REQ-3-08, REQ-3-09, REQ-3-03
- **Files:** `ecw/api/app.py`, `ecw/api/security.py`, `tests/api/test_security.py`
- **Tests first:** every response carries `Content-Security-Policy` with `default-src 'self'`, no external origin, `connect-src 'self'`, `frame-ancestors 'none'`; request with `Host: evil.example` → 400; state-changing request with a foreign `Origin` → 403; a request whose client address is not loopback → 403 (client address injected in the test); `serve(host="0.0.0.0")` raises `ValueError("ECW binds to 127.0.0.1 only")`; the uvicorn config built by `serve()` has `host == "127.0.0.1"`; no CORS headers are emitted.
- **Done when:** `uv run pytest tests/api/test_security.py -q`
- **Depends:** M0-T05

### [ ] M8-T02 Session store
- **Spec:** REQ-3-07, REQ-15-16
- **Files:** `ecw/api/session.py`, `ecw/api/migrations.py`, `tests/api/test_session_store.py`
- **Tests first:** `create()` makes `<ECW_HOME>/sessions/<id>/session.json` and `input/<original name>`; default home is `~/.ecw`; session JSON has `app_version` and `schema_version`; the stored input's SHA-256 equals the upload's; `list()` returns recent sessions newest first with dataset name and row count; loading a session written with `schema_version` 0 (fixture) runs the migration chain and saves version current; a session from a newer app version is refused with a clear message; writes are atomic (temp file in the same folder + `os.replace`).
- **Done when:** `uv run pytest tests/api/test_session_store.py -q`
- **Depends:** M8-T01

### [ ] M8-T03 Session state, undo/redo, revision guard
- **Spec:** REQ-10.4-01 (server half), REQ-10.4-04, review focus 5
- **Files:** `ecw/api/state.py`, `tests/api/test_state.py`
- **Tests first:** state = `config` (mapping, handling choices, split config + active version, per-feature threshold/criterion state, target FPR, deployment prevalence, models list, UI mode) + `log` (test evaluations, split versions, acknowledged warnings; append-only); every committed change pushes the previous `config` on the undo stack; undo then redo restores a byte-identical `config` JSON; undo/redo cover mapping, handling choices, split changes and threshold changes; undo never removes a test-log entry or a split version (N27); a new change after undo clears redo; each write carries the client's `revision`, a stale one → 409 `Session changed elsewhere. Reload to continue.`; derived results are cached by a hash of the relevant config and are never stored in `config`.
- **Done when:** `uv run pytest tests/api/test_state.py -q`
- **Depends:** M8-T02, M5-T09

### [ ] M8-T04 Dataset upload and mapping
- **Spec:** REQ-3-11, REQ-3-13 (`POST /dataset`), REQ-4-04, REQ-4-12
- **Files:** `ecw/api/routes/dataset.py`, `tests/api/test_dataset.py`
- **Tests first:** `POST /api/dataset` with shipped D02 CSV → 200 with session id, preview of the first 50 rows, inferred mapping, findings; upload is streamed to the session folder and no file is created outside `ECW_HOME` (tmp dir and system temp snapshotted before/after); multi-sheet Excel → 200 with `needs_sheet` and the sheet names, then `POST` with `sheet`; `PUT /api/mapping` re-validates and returns findings; V1/V2/V3 errors → `analysis_allowed: false`; file over the limit → 413 with the limit message; `POST /api/dataset/synthetic {id}` loads a shipped dataset the same way.
- **Done when:** `uv run pytest tests/api/test_dataset.py -q`
- **Depends:** M8-T03, M2-T15

### [ ] M8-T05 Profile endpoint
- **Spec:** REQ-3-13 (`GET /profile`)
- **Files:** `ecw/api/routes/profile.py`, `tests/api/test_profile.py`
- **Tests first:** `GET /api/profile` equals `ecw.core.profile` output for the session's dataset (deep equality after JSON round-trip); `GET /api/profile/feature/{name}` returns histograms, KDE, box stats; `GET /api/profile/correlation` returns the clustered matrix; responses carry `data_part: "all data, descriptive only"`.
- **Done when:** `uv run pytest tests/api/test_profile.py -q`
- **Depends:** M8-T04

### [ ] M8-T06 ROC and ranking endpoints
- **Spec:** REQ-3-13 (`POST /roc`), REQ-5.5-01
- **Files:** `ecw/api/routes/single.py`, `tests/api/test_roc.py`
- **Tests first:** `POST /api/roc {feature, part, direction_mode, form}` returns ROC and PR points, AUC [CI], pAUC, AP, direction badge, the threshold grid with TP/FP per threshold (binary-packed base64 arrays above 5,000 points), all equal to core output; `part: "test"` → 423 `TestLocked`; `GET /api/ranking` equals `rank_features`; expert query `pairwise=5` adds the DeLong matrix; second identical call is served from cache (core function called once, asserted with a spy).
- **Done when:** `uv run pytest tests/api/test_roc.py -q`
- **Depends:** M8-T05, M4-T11

### [ ] M8-T07 Threshold endpoint
- **Spec:** REQ-3-13 (`POST /threshold`), REQ-5-01, REQ-15-01 (server half), REQ-9-01
- **Files:** `ecw/api/routes/single.py`, `tests/api/test_threshold.py`, `tests/perf/test_threshold_latency.py`
- **Tests first:** `POST /api/threshold {feature, criterion, params}` returns the chosen rule text, confusion matrix with row percentages, metric cards (each with CI and catalog key), the plain sentence, Train and Validation metrics side by side when a split exists, warnings, `feasible`/`nearest_achievable`; `criterion: "manual", index | value` snaps; `commit: false` (drag) does not create an undo entry, `commit: true` (release) does; (`perf`) server time for a manual move, curve cached, median ≤ 10 ms at 10,000 rows and ≤ 30 ms at 100,000 rows over 200 moves.
- **Done when:** `uv run pytest tests/api/test_threshold.py -q && uv run pytest tests/perf/test_threshold_latency.py -q -m perf`
- **Depends:** M8-T06

### [ ] M8-T08 Split endpoint
- **Spec:** REQ-3-13 (`POST /split`), REQ-7.2-01
- **Files:** `ecw/api/routes/split.py`, `tests/api/test_split.py`
- **Tests first:** `POST /api/split {mode, proportions | dividers, seed, k}` with `preview: true` returns per-part summaries, per-part histograms for the selected feature and the checklist without changing state; `confirm: true` commits and returns the split version; grouped mode without a group column → 422 with a suggested action; v2 modes → 422 `Time-ordered split is not available in this version.`; after a test evaluation a new confirm returns a higher version and the old log entries keep their version.
- **Done when:** `uv run pytest tests/api/test_split.py -q`
- **Depends:** M8-T03, M5-T10

### [ ] M8-T09 Model fit and evaluate endpoints
- **Spec:** REQ-3-13 (`POST /model/fit`, `POST /model/evaluate`), REQ-7.4-01, REQ-10.2-08 (gate)
- **Files:** `ecw/api/routes/models.py`, `tests/api/test_models.py`
- **Tests first:** `POST /api/model/fit {family, features, settings}` returns the fitted model summary (formula in original units or rule text, coefficients, Validation metrics, warnings) and adds it to the comparison; no field of the response contains Test-part numbers (response walked recursively against the Test-row predictions); `POST /api/model/evaluate {config_name, target}` requires a name, logs, returns Test metrics and the updated evaluation count + warning; `GET /api/test-log` lists every evaluation; evaluating a single-feature threshold works through the same endpoint; `GET /api/model/{id}/export?format=json|python` returns the export.
- **Done when:** `uv run pytest tests/api/test_models.py -q`
- **Depends:** M8-T08, M6-T20, M6-T18

### [ ] M8-T10 Background tasks: bootstrap, rule search
- **Spec:** REQ-15-05 (cancellable), REQ-15-04 (progress), REQ-9.1-04 (B switch), REQ-9.2-01
- **Files:** `ecw/api/tasks.py`, `ecw/api/routes/uncertainty.py`, `tests/api/test_tasks.py`
- **Tests first:** `POST /api/uncertainty {target, refine: false}` runs B = 200 and returns CIs, ROC band, stability panel data; `refine: true` starts a task with B = 2,000 and returns a task id; `GET /api/tasks/{id}` reports progress 0…1 then the result; `DELETE /api/tasks/{id}` cancels within 500 ms and the task ends `cancelled`; a second task of the same kind for the same target supersedes the first; results are identical to calling core with the session-derived seed; rule search over all pairs runs as a task with progress.
- **Notes:** One worker thread; no external queue (N42).
- **Done when:** `uv run pytest tests/api/test_tasks.py -q`
- **Depends:** M8-T07, M6-T11

### [ ] M8-T11 Errors, slices, two-feature endpoints
- **Spec:** REQ-9.3-01, REQ-9.3-05, REQ-9.4-02, REQ-8.7-01
- **Files:** `ecw/api/routes/analysis.py`, `tests/api/test_analysis.py`
- **Tests first:** `GET /api/errors?target&part&tab&delta&offset&limit` pages the error table, equal to core; `GET /api/errors.csv` streams the CSV with `Content-Disposition`; `GET /api/slices?target&feature` equals core; `GET /api/two-feature?model&x&y` equals core; `POST /api/two-feature/manual` creates a manual model that then appears in the comparison; Test part → 423 unless that configuration has been evaluated.
- **Done when:** `uv run pytest tests/api/test_analysis.py -q`
- **Depends:** M8-T09, M7-T04, M6-T21

### [ ] M8-T12 Catalog, explanations and synthetic-data endpoints
- **Spec:** REQ-6-01 (API), REQ-6.1-02, REQ-10.2-01 (data)
- **Files:** `ecw/api/routes/catalog.py`, `tests/api/test_catalog.py`
- **Tests first:** `GET /api/catalog` returns the parsed `metrics.yaml` unchanged; `GET /api/explain/{metric}?target` returns the six fields with live counts substituted (equal to M3-T08); `GET /api/synthetic` lists shipped datasets with name and "demonstrates" text from the truth files; unknown metric → 404 with the valid keys.
- **Done when:** `uv run pytest tests/api/test_catalog.py -q`
- **Depends:** M8-T07

### [ ] M8-T13 Autosave and reload
- **Spec:** REQ-15-13, REQ-14.6-06 (server half), review focus 4
- **Files:** `ecw/api/session.py`, `tests/api/test_persistence.py`
- **Tests first:** every committed change writes the session file (mtime changes, content has the new config); a timer saves dirty sessions every 30 s (clock injected; advancing 29 s → no write, 30 s → write); after building a D17 analysis (mapping, threshold, split, LR fit, test evaluation), creating a fresh app on the same `ECW_HOME` and reloading gives identical JSON from `/api/threshold`, `/api/ranking`, `/api/model/…`, `/api/test-log`; read-only session folder → the change is kept in memory and the response carries a `save_failed` warning with a suggested action; a truncated `session.json` → load falls back to `session.json.bak` (previous good save) and says so.
- **Done when:** `uv run pytest tests/api/test_persistence.py -q`
- **Depends:** M8-T09

### [ ] M8-T14 Error envelope
- **Spec:** REQ-15-12, REQ-10.4-05 (errors)
- **Files:** `ecw/api/errors.py`, `tests/api/test_error_envelope.py`
- **Tests first:** every non-2xx body is `{error: {code, message, action}}` with non-empty `message` and `action`; an unexpected exception inside a route → 500 with code `internal`, a generic message, an action (`Save your session and report this with the log file at …`), the traceback written to `<ECW_HOME>/logs/` only, never in the response; every `EcwError` subclass in `ecw.core` declares `code` and `action` (enumerated in the test); Hypothesis fuzz of JSON bodies for `/api/threshold` and `/api/split` never yields a response without the envelope.
- **Done when:** `uv run pytest tests/api/test_error_envelope.py -q`
- **Depends:** M8-T09

### [ ] M8-T15 Endpoint determinism
- **Spec:** REQ-3-14, REQ-15-11 (same platform), P11 (models)
- **Files:** `tests/api/test_determinism.py`
- **Tests first:** the scripted D17 analysis run twice in two fresh processes produces byte-identical response bodies for every endpoint except fields named `timestamp`; changing the session seed changes split assignment and bootstrap CIs; `PUT /api/seed` is undoable and shown in `GET /api/session`.
- **Done when:** `uv run pytest tests/api/test_determinism.py -q`
- **Depends:** M8-T10

### [ ] M8-T16 `ecw serve`
- **Spec:** REQ-3-01
- **Files:** `ecw/cli.py`, `ecw/api/static/` (served), `tests/api/test_cli_serve.py`
- **Tests first:** `ecw serve --no-browser --port 0` in a subprocess prints `http://127.0.0.1:<port>`, `GET /` returns the app HTML and `GET /api/health` returns the version; the listening socket is bound to 127.0.0.1 only (checked from the process's socket table via `psutil`, a dev dependency); without `--no-browser`, `webbrowser.open` is called once with that URL (patched); a busy default port falls through to the next free one; `--host` is not an accepted option.
- **Done when:** `uv run pytest tests/api/test_cli_serve.py -q`
- **Depends:** M8-T01, M0-T09

### [ ] M8-T17 Sessions API
- **Spec:** REQ-10.2-01 (recent sessions), REQ-10.1-01 (save)
- **Files:** `ecw/api/routes/sessions.py`, `tests/api/test_sessions_api.py`
- **Tests first:** `GET /api/sessions` lists recent sessions (sandbox sessions excluded); `POST /api/sessions/{id}/open` loads it; `POST /api/session/save` forces a save and returns the path; `POST /api/session/undo` / `redo` return the new state and `can_undo`/`can_redo`; `GET /api/session` returns dataset name, row count, split version, seed, mode, revision.
- **Done when:** `uv run pytest tests/api/test_sessions_api.py -q`
- **Depends:** M8-T13

---

## M9 — Frontend (§2, §10)

Unit tests: Vitest + Testing Library (`frontend/tests`). E2E: pytest-playwright against a real `ecw serve` (`tests/e2e`), engine never mocked. Every interactive element has a stable `data-testid` and, where the walkthrough targets it, a `data-tour-id`. A UI task is done only when its Playwright test passes and I have looked at its screenshots (light and dark; guided and expert; empty, loading, error) against §10.3: class colors, number formats, square ROC, focus rings. Screenshots are saved under `tests/e2e/screenshots/<task>/` and listed in PROGRESS.

### [ ] M9-T01 Design tokens, themes, fonts, app shell
- **Spec:** REQ-10.1-01..05 (structure), REQ-10.3-01, REQ-10.3-04, REQ-10.3-06, REQ-3-05
- **Files:** `frontend/src/theme/{tokens.ts,tokens.css}`, `frontend/src/app/{Shell,TopBar,LeftRail,Drawer,StatusStrip}.tsx`, `frontend/tests/theme.test.ts`, `tests/e2e/test_shell.py`
- **Tests first:** Vitest — every text/background token pair has WCAG contrast ≥ 4.5 (≥ 3 for large text and chart marks against the surface) in light and dark, computed in the test; `classTrue` and `classFalse` are the only class colors and are distinguishable under simulated deuteranopia and protanopia (ΔE ≥ 20, computed); one font family (`Inter Variable`) with `font-variant-numeric: tabular-nums` on tables. E2E — shell shows top bar (dataset name + row count, split version, seed, Expert toggle, Undo, Redo, Save, Generate report), left rail with six steps, main canvas, right drawer, bottom strip hidden until a threshold exists; theme toggle persists across reload; fonts load from `/assets/` (request log has no other origin).
- **Notes:** Tokens are exported to `ecw/report/templates/tokens.css` at build time so the report uses the same palette.
- **Done when:** `npm --prefix frontend test -- theme && uv run pytest tests/e2e/test_shell.py -q`
- **Depends:** M8-T16

### [ ] M9-T02 API client and shared session store
- **Spec:** REQ-10.4-01
- **Files:** `frontend/src/api/{client.ts,types.gen.ts}`, `frontend/src/state/store.ts`, `frontend/tests/store.test.ts`, `scripts/gen_api_types.py`
- **Tests first:** `types.gen.ts` is generated from the FastAPI OpenAPI schema and a test fails if it is stale; the store holds one `session` object (revision, active feature, form, threshold state, part, model) and every view reads from it — a store action that changes the threshold triggers exactly one request and all subscribed selectors see the same response object; out-of-order responses are dropped by request sequence number (test resolves two requests in reverse order: the older one is ignored); a 409 shows the "changed elsewhere" banner.
- **Done when:** `npm --prefix frontend test -- store`
- **Depends:** M8-T17

### [ ] M9-T03 Number formatting
- **Spec:** REQ-10.3-03
- **Files:** `frontend/src/format/format.ts`, `frontend/tests/format.test.ts`
- **Tests first:** every case in `tests/fixtures/format_cases.json` (shared with M3-T08) passes: guided rates `91.3%`, expert `0.913`, CIs `[88.1, 94.0]`, counts `12,345`, thresholds with separating digits, NaN → `—`, tiny rates (`0.04%` not `0.0%` when non-zero: one significant digit below 0.1%).
- **Done when:** `npm --prefix frontend test -- format`
- **Depends:** M3-T08

### [ ] M9-T04 Chart primitives
- **Spec:** REQ-10.4-03, REQ-10.3-02 (frame), REQ-10.3-01 (markers)
- **Files:** `frontend/src/charts/{Frame,Axis,Tooltip,ExportMenu,Line,Bars,Scatter,Heatmap,BoxPlot,Contours}.tsx`, `frontend/tests/charts.test.tsx`, `tests/e2e/test_chart_tools.py`
- **Tests first:** Vitest — `Frame square` renders a plot area with equal width and height at three container sizes; markers for incorrect predictions are hollow and correct ones filled (shape, not color alone); every chart exposes a table alternative (`aria-describedby`) and a title. E2E — hovering a ROC point shows a tooltip with exact FPR, TPR, threshold; "Export SVG" downloads a file that parses as SVG with no external references; "Export PNG" downloads a PNG whose dimensions match; "Copy data as CSV" puts CSV with a header on the clipboard, values equal to the API response.
- **Done when:** `npm --prefix frontend test -- charts && uv run pytest tests/e2e/test_chart_tools.py -q`
- **Depends:** M9-T01

### [ ] M9-T05 Home screen
- **Spec:** REQ-10.2-01
- **Files:** `frontend/src/screens/Home.tsx`, `tests/e2e/test_home.py`
- **Tests first:** empty state (no sessions) shows "Load file" as the primary action, "Try a synthetic dataset" and "Start walkthrough"; with sessions, the recent list shows name, rows, date and opens one on click; choosing a synthetic dataset lands on Load and map with the mapping pre-filled; tutorial completion marks render (data from M11-T03; hidden until then).
- **Done when:** `uv run pytest tests/e2e/test_home.py -q`
- **Depends:** M9-T02

### [ ] M9-T06 Load and map screen
- **Spec:** REQ-10.2-02, REQ-4-04, REQ-4-12, REQ-4-17 (UI)
- **Files:** `frontend/src/screens/LoadMap.tsx`, `frontend/src/screens/load/{DropZone,Preview,MappingTable,Findings,HandlingChoices}.tsx`, `tests/e2e/test_load_map.py`
- **Tests first:** dropping D02 CSV shows the first 50 rows, the inferred mapping and "Confirm mapping"; multi-sheet Excel shows a sheet picker first; swapping the positive value updates class counts; errors (three-valued label fixture) disable "Confirm mapping" and list values and counts; D13 shows each warning with its row count and the V5–V8 handling controls, and changing a V5 policy updates the counts; in guided mode each warning needs "I understand" before Confirm is enabled, in expert mode warnings are badges and Confirm is enabled; an unreadable file shows the error message and its suggested action; loading state shows inline progress.
- **Done when:** `uv run pytest tests/e2e/test_load_map.py -q`
- **Depends:** M9-T05

### [ ] M9-T07 Profile screen
- **Spec:** REQ-10.2-03, REQ-4-13..16 (UI)
- **Files:** `frontend/src/screens/Profile.tsx`, `tests/e2e/test_profile_screen.py`
- **Tests first:** summary bar numbers for D02 equal `/api/profile`; table sorts by AUC by default and re-sorts on header click and via keyboard; selecting a row shows overlaid class histograms with shared bins, a KDE toggle and per-class box plots; heatmap renders features in clustered order with a tooltip per cell; "all data, descriptive only" label is visible; "Pick a feature" opens Single feature for that feature.
- **Done when:** `uv run pytest tests/e2e/test_profile_screen.py -q`
- **Depends:** M9-T06, M9-T04

### [ ] M9-T08 Ranking table
- **Spec:** REQ-5.5-01, REQ-5.5-02, REQ-5.5-03 (UI)
- **Files:** `frontend/src/screens/single/RankingTable.tsx`, `tests/e2e/test_ranking.py`
- **Tests first:** columns: direction, AUC [95% CI], pAUC, KS, TPR at target FPR (header states the FPR used), Youden J and threshold, missing %, class sparkline; rows for D17 equal `/api/ranking`; sortable by each column; clicking a row (or Enter) opens the threshold view for it; expert mode shows the pairwise DeLong matrix for the top 5; excluded (V9) features are greyed with the reason.
- **Done when:** `uv run pytest tests/e2e/test_ranking.py -q`
- **Depends:** M9-T07

### [ ] M9-T09 Distribution panel with draggable threshold
- **Spec:** REQ-5.4-01, REQ-5.4-06, REQ-5.1-10 (UI statement)
- **Files:** `frontend/src/screens/single/DistributionPanel.tsx`, `frontend/tests/distribution.test.tsx`, `tests/e2e/test_distribution.py`
- **Tests first:** Vitest — dragging maps pixel → value → nearest grid index (snap) using the threshold grid from `/api/roc`; band form renders two lines and keeps `a ≤ b`. E2E — histograms for both classes share bins; TP/FP/FN/TN regions are shaded and labeled in the legend; dragging the line changes the threshold shown in the status strip; with focus on the line, ArrowRight moves one grid step and Shift+ArrowRight ten; the line has `role="slider"` with `aria-valuetext` = the rule text; band form shows the note `A band has two parameters and overfits more easily than a single threshold. Confirm it on validation data.`
- **Done when:** `npm --prefix frontend test -- distribution && uv run pytest tests/e2e/test_distribution.py -q`
- **Depends:** M9-T08

### [ ] M9-T10 ROC and PR panels
- **Spec:** REQ-5.4-02, REQ-5.4-03, REQ-10.3-02, REQ-5.2-05 (promotion)
- **Files:** `frontend/src/screens/single/{RocPanel,PrPanel}.tsx`, `tests/e2e/test_roc_pr_panels.py`
- **Tests first:** ROC plot area is square (bounding box width = height ± 1 px) with both axes 0–1, dashed grey chance line, large operating-point marker with crosshair lines to both axes, bootstrap band shaded, and the criterion-optimal point drawn with a different marker from the manual point; the PR panel shows the same operating point; on D05 (1% positives) PR is in the main position and ROC secondary, on D02 the reverse; an imbalance note explains the promotion.
- **Done when:** `uv run pytest tests/e2e/test_roc_pr_panels.py -q`
- **Depends:** M9-T09

### [ ] M9-T11 Confusion matrix, metric cards, status strip
- **Spec:** REQ-5.4-04, REQ-5.4-05, REQ-10.1-05, REQ-9-01 (UI)
- **Files:** `frontend/src/screens/single/{ConfusionMatrix,MetricCards}.tsx`, `frontend/src/app/StatusStrip.tsx`, `tests/e2e/test_cards.py`
- **Tests first:** matrix shows counts with thousands separators and row percentages; correct cells and error cells differ by color and by a text/pattern cue; cards for TPR, FPR, TNR, precision, NPV, F1, MCC, accuracy each show value, CI in brackets and an ⓘ; values equal `/api/threshold`; the plain sentence matches the API string; when a deployment prevalence is set, precision and NPV show both in-data and deployment values; status strip shows feature/model, rule text, TPR, FPR, data part and appears once a threshold exists; Train and Validation columns appear side by side after a split.
- **Done when:** `uv run pytest tests/e2e/test_cards.py -q`
- **Depends:** M9-T10

### [ ] M9-T12 Criterion picker
- **Spec:** REQ-5.3-12, REQ-5.3-13 (UI), REQ-5.4-07, REQ-2-04
- **Files:** `frontend/src/screens/single/CriterionPicker.tsx`, `tests/e2e/test_criterion_picker.py`
- **Tests first:** guided mode lists exactly three presets: Balanced (Youden), Target false-alarm rate, Target catch rate; expert lists all eleven criteria of §5.3 and a cost-matrix editor; parameter fields appear beside the dropdown for the chosen criterion (α, β, p + prevalence, Fβ's β, costs + prevalence); an unreachable target FPR shows the engine's message and an "Use nearest achievable (2.0%)" button that sets the manual point; "Reset to criterion" returns the slider to the computed optimum; invalid parameter values show inline validation, no request sent.
- **Done when:** `uv run pytest tests/e2e/test_criterion_picker.py -q`
- **Depends:** M9-T11

### [ ] M9-T13 Stability panel and Refine
- **Spec:** REQ-9.2-01, REQ-9.2-02 (UI), REQ-9.1-04 (Refine), REQ-2-07
- **Files:** `frontend/src/screens/single/StabilityPanel.tsx`, `tests/e2e/test_stability_panel.py`
- **Tests first:** panel shows the histogram of bootstrap thresholds, the 95% range, the resulting TPR/FPR ranges and the verdict line from the API; D16 reads "Unstable…", D02 d′ = 2 "Stable…"; "Refine" starts the B = 2,000 task, shows inline progress (not a modal) and a Cancel button, and updates the CIs on completion; expert mode exposes B and the pAUC range; a `widened` interval shows a footnote.
- **Done when:** `uv run pytest tests/e2e/test_stability_panel.py -q`
- **Depends:** M9-T12, M8-T10

### [ ] M9-T14 Split screen
- **Spec:** REQ-10.2-05, REQ-7.2-01..03 (UI), REQ-7.3-01..05 (UI), REQ-7.1-07 (UI), REQ-2-05
- **Files:** `frontend/src/screens/Split.tsx`, `frontend/src/screens/split/{SplitBar,PartHistograms,Checklist}.tsx`, `frontend/tests/splitbar.test.tsx`, `tests/e2e/test_split_screen.py`
- **Tests first:** Vitest — divider drag snaps to 5%; typed 61/19/20 is kept; dividers cannot cross. E2E — default bar shows 60/20/20 with row count, a mini stacked true/false bar and prevalence in each segment; dragging a divider updates counts live (preview call); three overlaid class-conditional histograms for the selected feature; checklist shows pass/warn/error icons with text (icon + label, not color alone); the seed is shown and editable; guided mode offers only stratified random; expert adds Random, Grouped (disabled with a reason when no group column), k-fold; time-ordered and manual are listed as "planned" and disabled; dividers operable by keyboard; "Confirm split" commits and shows the split version in the top bar; an `error` check disables Confirm.
- **Done when:** `npm --prefix frontend test -- splitbar && uv run pytest tests/e2e/test_split_screen.py -q`
- **Depends:** M9-T04, M8-T08

### [ ] M9-T15 Combine: features and model setup
- **Spec:** REQ-10.2-06 (setup), REQ-8.3-01..04 (UI), REQ-2-06
- **Files:** `frontend/src/screens/Combine.tsx`, `frontend/src/screens/combine/{FeatureSelector,L1Path,ModelForm,ModelList}.tsx`, `tests/e2e/test_combine_setup.py`
- **Tests first:** feature checklist is pre-sorted by single-feature AUC and stops at max features (5) with a message; the L1 path slider shows which features enter and plots Validation AUC/pAUC against the number of non-zero features; guided mode offers Logistic regression and Depth-2 tree with defaults and no hyperparameter fields; expert offers LR (penalty, C, class weights), LDA (shrinkage), rule search (pair or all pairs, grid size), tree (depth 1–4, min leaf, class weights), interactions (pairs, squares), forward stepwise, missing indicators and transforms; fitting shows inline progress; rule search over all pairs shows progress and Cancel; fitted models appear in the model list with their formula or rule text; no split yet → an empty state that links to Split.
- **Done when:** `uv run pytest tests/e2e/test_combine_setup.py -q`
- **Depends:** M9-T14, M8-T09

### [ ] M9-T16 Combine: comparison panel and test gate
- **Spec:** REQ-8.6-01..04 (UI), REQ-7.4-01..03 (UI), REQ-10.2-08, REQ-8.5-02 (UI), REQ-8.5-04 (UI)
- **Files:** `frontend/src/screens/combine/{ComparisonPanel,TestGate,RoundingPanel,ExportMenu}.tsx`, `tests/e2e/test_comparison_gate.py`
- **Tests first:** comparison table rows (baseline + models) with AUC [CI], pAUC, TPR at target FPR, Δ, paired p equal the API; overlaid ROC curves; verdict line equals the API string; before evaluation no Test number is in the DOM (page text searched for the Test metrics obtained separately through the API in a throwaway session); "Evaluate on test" asks for a configuration name, then shows Test results; the button then reads "Evaluate on test (1)" with the repeated-evaluation warning; the log lists every evaluation; the gate behaves the same in guided and expert mode; rounding panel shows the metric change for k significant digits; export menu downloads JSON and Python.
- **Done when:** `uv run pytest tests/e2e/test_comparison_gate.py -q`
- **Depends:** M9-T15

### [ ] M9-T17 Two-feature view
- **Spec:** REQ-8.7-01..03 (UI)
- **Files:** `frontend/src/screens/combine/TwoFeatureView.tsx`, `tests/e2e/test_two_feature.py`
- **Tests first:** scatter colored by class with filled/hollow for correct/incorrect; a linear model draws a line, a rule or tree draws step regions; D17 (8,000 points) shows per-class density contours and no point marks; expert mode: dragging a line endpoint or a rule threshold creates a "Manual boundary" model that appears in the comparison; endpoints are keyboard-operable.
- **Done when:** `uv run pytest tests/e2e/test_two_feature.py -q`
- **Depends:** M9-T16, M8-T11

### [ ] M9-T18 Error table and slices
- **Spec:** REQ-9.3-01..05 (UI), REQ-9.4-02, REQ-9.4-03 (UI)
- **Files:** `frontend/src/screens/combine/{ErrorTable,Slices}.tsx`, `tests/e2e/test_errors_slices.py`
- **Tests first:** tabs FP, FN, Near misses, All with counts; default sort by absolute margin descending; columns include row ID, label, prediction, score, both margins and features; linear models show a contribution bar per row; "Export CSV" downloads rows whose IDs equal the API's; slice table per decile with Wilson CIs, flagged slices first and marked with an icon + text, greyed slices not flagged; the table is virtualized (10,000 rows scroll without layout shift) and keyboard-navigable.
- **Done when:** `uv run pytest tests/e2e/test_errors_slices.py -q`
- **Depends:** M9-T16

### [ ] M9-T19 Explanation drawer and warnings
- **Spec:** REQ-6-01 (UI), REQ-6.1-01, REQ-6.1-02 (UI), REQ-6.4-01..05 (UI), REQ-10.1-04, REQ-2-03
- **Files:** `frontend/src/drawer/{ExplanationPanel,WarningsList,InfoIcon}.tsx`, `tests/e2e/test_drawer.py`
- **Tests first:** clicking any ⓘ opens the drawer on that metric with the six fields in order (name + aliases, meaning, formula, your data now, when it matters, pitfall), texts equal `/api/catalog`, live counts equal the current confusion matrix and update when the threshold moves; every metric label on every screen has an ⓘ bound to a catalog key (DOM scan: no element with `data-metric` lacks a catalog entry); guided mode: drawer pinned open and "What does this mean?" panels expanded; expert: collapsed, hovering ⓘ shows the one-line meaning; each contextual warning appears next to the affected number and in the drawer's warnings list; clicking a warning badge opens the drawer.
- **Done when:** `uv run pytest tests/e2e/test_drawer.py -q`
- **Depends:** M9-T11, M8-T12

### [ ] M9-T20 Guided and expert modes
- **Spec:** REQ-2-01, REQ-2-02, REQ-2-07, REQ-2-08, REQ-10.1-02, REQ-10.2-08, REQ-10.3-05, REQ-14.6-04
- **Files:** `frontend/src/app/{ModeToggle,Stepper}.tsx`, `frontend/src/state/mode.ts`, `tests/e2e/test_modes.py`
- **Tests first:** default mode is guided; the left rail is a linear stepper (Load → Profile → Single feature → Split → Combine → Report) where later steps are disabled until the previous is complete, each with state empty/done/warning; expert allows any step; unacknowledged warnings block "next" in guided and show as non-blocking badges in expert; expert shows compact tables/smaller charts (density class asserted) and guided larger charts with fewer columns; the toggle persists across reload; `test_expert_toggle_preserves_state` — mid-analysis on D17, ten toggles at random points (seeded) leave `GET /api/session` config byte-identical except `ui_mode`, and the threshold, feature and scroll target unchanged.
- **Done when:** `uv run pytest tests/e2e/test_modes.py -q`
- **Depends:** M9-T19, M9-T16

### [ ] M9-T21 Undo, redo, save
- **Spec:** REQ-10.4-04 (UI), REQ-10.1-01 (controls), REQ-14.6-05, REQ-14.6-06
- **Files:** `frontend/src/app/TopBar.tsx`, `tests/e2e/test_undo_save.py`
- **Tests first:** Undo/Redo buttons and Ctrl+Z / Ctrl+Shift+Z work and are disabled at the ends; `test_undo_redo_20_random_actions` — 20 seeded random actions drawn from mapping changes, handling choices, split changes and threshold changes; 20 undos give a session `config` JSON identical to the start (empty diff), 20 redos identical to the end; a slider drag is one undo step; `test_save_restart_reload` — save, kill the server process, start it again, reopen the session: every visible number on Single feature and Combine equals its value before; an autosave indicator shows "Saved" / "Saving…" / "Not saved — <action>".
- **Done when:** `uv run pytest tests/e2e/test_undo_save.py -q`
- **Depends:** M9-T20

### [ ] M9-T22 Empty, loading and error states
- **Spec:** REQ-10.4-05, REQ-10.4-02 (progress indicator), REQ-15-12 (UI)
- **Files:** `frontend/src/app/{EmptyState,InlineProgress,ErrorState,ErrorBoundary}.tsx`, `tests/e2e/test_states.py`
- **Tests first:** parametrized over the seven screens × {empty, loading, error}: empty shows what to do next with a primary button; loading (API delayed by a test-only server flag) shows an inline progress indicator within 150 ms and no modal (`[role=dialog]` absent); error (API forced to fail by the flag) shows the envelope's message and action and a Retry; a thrown render error is caught by the boundary with the same layout; screenshots of all 21 states are saved for review.
- **Done when:** `uv run pytest tests/e2e/test_states.py -q`
- **Depends:** M9-T18

### [ ] M9-T23 Keyboard operation and accessibility
- **Spec:** REQ-10.4-06, REQ-14.1-06 (axe)
- **Files:** `frontend/src/**` (fixes), `tests/e2e/test_a11y.py`, `tests/e2e/axe.py`
- **Tests first:** axe-core (vendored from `node_modules`, injected from disk) reports zero serious or critical violations on each of the seven screens in light and dark, guided and expert; every interactive element is reachable by Tab in visual order and has a visible focus indicator (computed outline/box-shadow differs from unfocused); tables support arrow-key row navigation and Enter to open; sliders respond to arrows, Shift+arrows, Home, End; the stepper is operable by keyboard; no keyboard trap in the drawer.
- **Done when:** `uv run pytest tests/e2e/test_a11y.py -q`
- **Depends:** M9-T22

### [ ] M9-T24 Responsive grid
- **Spec:** REQ-10.1-03
- **Files:** `frontend/src/app/Grid.tsx`, `tests/e2e/test_layout.py`
- **Tests first:** at 1,600 px viewport the Single feature canvas has 3 chart columns; at 1,280 px 2 columns; at 1,599 px 2; at 1,279 px 1 column with no horizontal scrollbar on the page; the ROC plot stays square at each width.
- **Done when:** `uv run pytest tests/e2e/test_layout.py -q`
- **Depends:** M9-T11

### [ ] M9-T25 Linked-state latency
- **Spec:** REQ-5.4-08, REQ-10.4-01, REQ-10.4-02, REQ-14.6-03, REQ-15-01 (10,000 rows)
- **Files:** `tests/e2e/test_linked_state.py`
- **Tests first:** on D17 padded to 10,000 rows: after a programmatic slider move, a `MutationObserver` records when the histogram line, ROC point, PR point, confusion matrix, each metric card and the status strip last changed; all show the new threshold's values (compared with the API response for that index) and the last change is ≤ 100 ms after the input event (median of 30 moves; 95th percentile reported); no view shows a value from a different threshold at the end of a 50-move burst; changing feature, split part or model also updates all six views.
- **Done when:** `uv run pytest tests/e2e/test_linked_state.py -q`
- **Depends:** M9-T13

---

## M10 — Report (§11)

### [ ] M10-T01 PDF renderer spike and interface
- **Spec:** REQ-3-06, REQ-11.1-02 (mechanics)
- **Files:** `ecw/report/pdf.py`, `tests/report/test_pdf_renderer.py`
- **Tests first:** `render_pdf(html: str, sections: list[SectionMark]) -> bytes` on a 3-section fixture: pages are A4 (595 × 842 pt ± 1); every page's extracted text contains `Page k of n` and the title of the section the page belongs to; text is selectable and charts are vector (no raster image objects for chart content, checked with pypdf); the renderer process makes no outbound connection (network guard log empty; Chromium launched with `--host-resolver-rules=MAP * ~NOTFOUND`, background networking and component updates disabled, every non-`data:`/`about:` request aborted and recorded); temp profile directory is inside the session folder and removed afterwards; if no renderer is available → `PdfUnavailable` with the install action; `PdfRenderer` is a protocol with `ChromiumRenderer` default and `WeasyPrintRenderer` selected when installed and configured.
- **Notes:** Runs first in M10 on Windows and Linux (risk R4). Section headers and page numbers are stamped with pypdf from an overlay built from the page → section map (hidden per-section markers located by text extraction).
- **Done when:** `uv run pytest tests/report/test_pdf_renderer.py -q`
- **Depends:** M8-T16

### [ ] M10-T02 Report data model
- **Spec:** REQ-11-01, REQ-11.2-01..10 (content), REQ-14.7-01 (source of numbers)
- **Files:** `ecw/report/data.py`, `tests/report/test_report_data.py`
- **Tests first:** `build_report_data(session, options, clock) -> ReportData` contains, per section, exactly the items of §11.2: summary (verdict, recommended rule, headline Test metrics with CIs or "not evaluated on test", ≤ 3 caveats, dataset, date, author), data (file name, SHA-256, rows, class counts, mapped columns, V5–V8 choices and counts, warnings), split (mode, proportions, seed, per-part counts and prevalence, checklist), screening (top 10 rows, top 3 ROC curves), operating point (criterion + params, histograms, ROC, PR, matrix, metric table with CIs, stability), models (only if fitted), errors (FP/FN counts, 10 most confident errors, slices flagged first), test log (every entry), glossary (only metrics used), reproducibility (app version, library versions, seed, settings JSON, data hash); every numeric leaf carries the raw engine value and is the same object the API returns (no recomputation: the engine functions are spied and not called again when results are cached); bootstrap CIs are at B = 2,000.
- **Done when:** `uv run pytest tests/report/test_report_data.py -q`
- **Depends:** M8-T15, M7-T04

### [ ] M10-T03 Finding sentences
- **Spec:** REQ-11.3-01, REQ-11.3-02
- **Files:** `ecw/report/sentences.py`, `ecw/report/templates/sentences.yaml`, `tests/report/test_sentences.py`
- **Tests first:** one template per section; screening with AUC 0.91 [0.89, 0.93] and runner-up 0.87 → exactly ``Feature `ttc_s` separates the classes best (AUC 0.91 [0.89, 0.93]); the next best is 0.04 lower.``; each template has tests for its branches (single feature only, no split, no test evaluation, band rule, no model better than baseline); every placeholder is filled (no `{`/`}` left) for Hypothesis-generated `ReportData`; sentences are produced only by template substitution (the module imports no text-generation code and all output strings match a template regex).
- **Done when:** `uv run pytest tests/report/test_sentences.py -q`
- **Depends:** M10-T02

### [ ] M10-T04 Caveats
- **Spec:** REQ-11.3-05, REQ-14.7-02
- **Files:** `ecw/report/caveats.py`, `tests/report/test_caveats.py`
- **Tests first:** parametrized over the six warning types (small counts, in-sample result, repeated test evaluation, prevalence mismatch, unstable threshold, flagged slices): triggering it in a session yields a caveat with fixed wording on page 1; with more than three, the three highest-priority appear on page 1 followed by `2 more caveats are listed in section 5` and the rest appear in their sections — none is dropped; there is no option that removes a caveat (API schema has no such field); priority order: in-sample, repeated test evaluation, small counts, unstable threshold, prevalence mismatch, flagged slices.
- **Done when:** `uv run pytest tests/report/test_caveats.py -q`
- **Depends:** M10-T02

### [ ] M10-T05 SVG charts
- **Spec:** REQ-11.3-03, REQ-10.3-01, REQ-10.3-02
- **Files:** `ecw/report/svg.py`, `tests/report/test_svg.py`
- **Tests first:** histogram-with-threshold, ROC (single, overlay, with band), PR, stability histogram, coefficient bars: each returns well-formed SVG (parsed with `xml.etree`) with a title that states the finding (from M10-T03), axis labels including units, a legend only when > 1 series, and a caption naming the data part; ROC/PR plot areas are square with 0–1 axes and a dashed chance line; class colors come from `tokens.css`; data points carry `data-tip` attributes; no `<image>`, no external `href`; output is byte-identical across runs.
- **Done when:** `uv run pytest tests/report/test_svg.py -q`
- **Depends:** M10-T03

### [ ] M10-T06 HTML report
- **Spec:** REQ-11.1-01, REQ-11.2-01..10 (layout), REQ-11.3-04, REQ-11.3-06, REQ-11.3-07, REQ-4-17 (report), REQ-7.4-03, REQ-14.7-04
- **Files:** `ecw/report/html.py`, `ecw/report/templates/{report.html.j2,report.css,tooltip.js}`, `tests/report/test_html.py`
- **Tests first:** output is one file with no `src`/`href` to anything but `data:` and `#` anchors (fonts, CSS, JS inlined); sections appear in the order of §11.2; page-1 block contains the verdict sentence, the highlighted rule, headline metrics with CIs, caveats, dataset, date, author; toggles can drop sections 4, 6, 7, 9 and a request to drop 1–3, 5, 8 or 10 is rejected; section 6 is absent when no model is fitted; author notes render in a block labeled `Author note` and are HTML-escaped; glossary lists exactly the metrics that appear in the body, with catalog texts; numbers are formatted by `ecw.core.format` in the session's mode; the test-log section lists every evaluation; opened in Playwright with all network requests blocked, every chart is visible and hovering a ROC point shows a tooltip (REQ-14.7-04); Jinja2 autoescape is on (a feature named `<script>` renders as text).
- **Done when:** `uv run pytest tests/report/test_html.py -q`
- **Depends:** M10-T04, M10-T05

### [ ] M10-T07 PDF report
- **Spec:** REQ-11.1-02, REQ-11.3-08, REQ-14.7-03
- **Files:** `ecw/report/pdf.py`, `ecw/report/templates/print.css`, `tests/report/test_pdf.py`
- **Tests first:** PDFs render for scripted D01, D05 and D17 analyses; the D17 standard analysis (target FPR 1% threshold, 60/20/20 split, logistic regression on the top 5 features, one test evaluation) has 6–10 pages; page numbers and section headers on every page; no figure is split across pages (each chart's bounding box lies on one page) and any table continuing onto a new page repeats its header row; fonts are embedded; the page-1 text contains the rule, the Test metrics and the caveats.
- **Done when:** `uv run pytest tests/report/test_pdf.py -q`
- **Depends:** M10-T01, M10-T06

### [ ] M10-T08 JSON report
- **Spec:** REQ-11.1-03
- **Files:** `ecw/report/json_report.py`, `ecw/report/report.schema.json`, `tests/report/test_json_report.py`
- **Tests first:** validates against the schema; `classifier` equals the M6-T17 export of the recommended configuration; `numbers` contains every numeric leaf of `ReportData` at full precision with its section and key; `test_log`, `caveats`, `settings`, `versions` present; no NaN/Infinity literals (null + reason instead).
- **Done when:** `uv run pytest tests/report/test_json_report.py -q`
- **Depends:** M10-T02, M6-T17

### [ ] M10-T09 Report endpoint and screen
- **Spec:** REQ-3-13 (`POST /report`), REQ-10.2-07, REQ-10.1-01 (Generate report)
- **Files:** `ecw/api/routes/report.py`, `frontend/src/screens/Report.tsx`, `tests/api/test_report_api.py`, `tests/e2e/test_report_screen.py`
- **Tests first:** API — `POST /api/report {format, sections, notes}` returns HTML, PDF (as a task with progress) or JSON; with no threshold set → 409 with the action `Set an operating point first`. E2E — the Report screen shows a preview, toggles for sections 4, 6, 7, 9 (others shown as always included), a note field per section and Export HTML / PDF / JSON buttons that download files; "Generate report" in the top bar opens the screen; the empty state explains what is missing.
- **Done when:** `uv run pytest tests/api/test_report_api.py tests/e2e/test_report_screen.py -q`
- **Depends:** M10-T07, M10-T08, M9-T22

### [ ] M10-T10 Report numbers equal engine output; snapshots
- **Spec:** REQ-14.7-01, REQ-14.1-07, REQ-11.3-04
- **Files:** `tests/report/test_numbers_match.py`, `tests/report/test_snapshot.py`, `tests/report/snapshots/`
- **Tests first:** every element with `data-num-key` in the HTML report (all numbers are emitted through one macro that adds it) has text equal to `format(engine value)` where the engine value is fetched from the API for the same session — for the D01, D05 and D17 scripted analyses; the same keys in the JSON report equal the raw API values exactly; text extracted from the PDF contains each formatted headline number; a body number without `data-num-key` fails the test (regex scan of text nodes for digits outside whitelisted elements); layout snapshot: the HTML structure (tag/class skeleton with numbers masked) equals the stored snapshot, updated only by an explicit `--snapshot-update` run that is noted in PROGRESS.
- **Done when:** `uv run pytest tests/report/test_numbers_match.py tests/report/test_snapshot.py -q`
- **Depends:** M10-T09

### [ ] M10-T11 Report latency
- **Spec:** REQ-15-06
- **Files:** `tests/perf/test_report_perf.py`
- **Tests first:** (`perf`) for the D17 analysis with cached results: HTML ≤ 5 s, PDF ≤ 20 s (best of 3).
- **Done when:** `uv run pytest tests/perf/test_report_perf.py -q -m perf`
- **Depends:** M10-T09

---

## M11 — Walkthrough and tutorials (§13)

### [ ] M11-T01 Tutorial schema and loader
- **Spec:** REQ-13.1-05
- **Files:** `ecw/tutorials/{schema.json,loader.py}`, `tests/unit/tutorials/test_schema.py`
- **Tests first:** a tutorial file has `id`, `title`, `minutes`, `datasets`, `takeaway`, `steps[]`; a step has `target` (a `data-tour-id`), `instruction`, optional `action` (`click`, `set_value`, `select`, `drag_threshold_to`, `press_keys`, `navigate`, `load_dataset`, `upload_shipped`), optional `expect` (predicates), optional `checkpoint` (`question`, `answer` predicate, `hint`); invalid files fail with the file, step index and reason; every `target` in every shipped tutorial exists in the frontend's generated list of `data-tour-id`s (`frontend/src/tour/ids.gen.json`); v2 ids (`T7`, `T9`) are rejected by the loader's version filter; editing a YAML instruction changes the served content with no code change.
- **Done when:** `uv run pytest tests/unit/tutorials/test_schema.py -q`
- **Depends:** M9-T23

### [ ] M11-T02 State predicates
- **Spec:** REQ-13.1-04 (checking)
- **Files:** `ecw/tutorials/predicates.py`, `tests/unit/tutorials/test_predicates.py`
- **Tests first:** `path` resolves against a read-only tutorial view of the session (`ranking[0].feature`, `threshold.criterion`, `threshold.metrics.fpr`, `split.confirmed`, `test_log.count`, `models[-1].family`, `findings.unresolved`); operators `equals`, `approx` (with `tol`), `in`, `exists`, `gte`, `lte`; `answer: {path: "ranking[0].feature"}` compares the user's answer with the live value; unknown paths raise at load time, not at run time; no use of `eval`/`exec` (AST scan of the module).
- **Done when:** `uv run pytest tests/unit/tutorials/test_predicates.py -q`
- **Depends:** M11-T01

### [ ] M11-T03 Sandbox sessions, progress, first launch
- **Spec:** REQ-13.1-01, REQ-13.1-02, REQ-13.2-01
- **Files:** `ecw/api/routes/tutorials.py`, `ecw/api/prefs.py`, `tests/api/test_tutorials_api.py`
- **Tests first:** `POST /api/tutorials/{id}/start` creates a session under `<ECW_HOME>/sandbox/` that does not appear in `GET /api/sessions`; progress (tutorial, step index, mode) is saved after every step and `resume` returns to the same step and state after a server restart; `GET /api/tutorials` lists T1–T6 and T8 with `core: true` for T1–T5, minutes, completion state; completing the last step marks the tutorial complete in `prefs.json`; `first_launch` is true until the walkthrough offer is accepted or dismissed.
- **Done when:** `uv run pytest tests/api/test_tutorials_api.py -q`
- **Depends:** M11-T02, M8-T17

### [ ] M11-T04 Overlay engine
- **Spec:** REQ-13.1-03, REQ-13.1-04
- **Files:** `frontend/src/tour/{TourOverlay,TourRunner,actions}.ts(x)`, `frontend/tests/tour.test.tsx`, `tests/e2e/test_tour_engine.py`
- **Tests first:** Vitest — the runner advances only when a step's `expect` predicates pass (checked by the API); "Show me" dispatches the step's action through the same UI event path a user would trigger; "Let me do it" performs no action and waits. E2E on a 4-step fixture tutorial: the target element is highlighted and the rest dimmed, the instruction is next to it and stays inside the viewport; a wrong checkpoint answer shows the hint and allows another try (not blocked); a right answer advances; Esc pauses and "Resume walkthrough" on Home returns to the step; the overlay is keyboard-operable and passes axe; first launch offers the walkthrough.
- **Done when:** `npm --prefix frontend test -- tour && uv run pytest tests/e2e/test_tour_engine.py -q`
- **Depends:** M11-T03

### [ ] M11-T05 Tutorial runner for E2E
- **Spec:** REQ-13.1-05 (run as tests), REQ-14.6-01
- **Files:** `tests/e2e/tutorial_runner.py`, `tests/e2e/test_tutorials.py`
- **Tests first:** `run_tutorial(page, id, mode)` — Show-me mode clicks "Show me" on every step; Let-me-do-it mode performs each step's `action` with real Playwright input (mouse, keyboard) and answers each checkpoint with the value read from the page text (not from the API); both assert every `expect` passes and the tutorial is marked complete; parametrized over the shipped tutorials × 2 modes; the fixture tutorial from M11-T04 passes in both modes.
- **Done when:** `uv run pytest tests/e2e/test_tutorials.py -q -k fixture`
- **Depends:** M11-T04

### [ ] M11-T06 T1 Your first ROC curve (D02)
- **Spec:** T1
- **Files:** `ecw/tutorials/t1.yaml`
- **Tests first:** passes the runner in both modes; steps cover load, map columns, read the profile, open the top feature; checkpoints: "Which feature has the highest AUC?" (answer from `ranking[0].feature`), "What share of true events does this threshold catch?" (TPR, `approx` 0.005); takeaway text covers TPR, FPR, AUC and class overlap; `minutes: 8`.
- **Done when:** `uv run pytest tests/e2e/test_tutorials.py -q -k T1`
- **Depends:** M11-T05

### [ ] M11-T07 T2 Choosing a threshold (D17)
- **Spec:** T2, REQ-14.6-07
- **Files:** `ecw/tutorials/t2.yaml`, `tests/e2e/test_t2_keyboard.py`
- **Tests first:** passes the runner in both modes; steps: Youden, then target FPR = 1%, drag the slider, read the confusion matrix; checkpoints: FPR under each criterion, number of false alarms per 1,000 false events; `test_t2_keyboard_only` — the whole T2 flow completed with keyboard input only (no mouse events dispatched; asserted by a page-level listener that fails on `pointerdown`).
- **Done when:** `uv run pytest tests/e2e/test_tutorials.py tests/e2e/test_t2_keyboard.py -q -k "T2 or keyboard"`
- **Depends:** M11-T05

### [ ] M11-T08 T3 Rare events (D05)
- **Spec:** T3, S17 (UI half)
- **Files:** `ecw/tutorials/t3.yaml`
- **Tests first:** passes the runner in both modes; steps: compare accuracy with the PR curve, set deployment prevalence; expects: PR panel promoted, accuracy-trap note visible, both precisions shown after setting prevalence; checkpoint: "What accuracy does 'always false' reach?" (99%).
- **Done when:** `uv run pytest tests/e2e/test_tutorials.py -q -k T3`
- **Depends:** M11-T05

### [ ] M11-T09 T4 Direction and bands (D03, D04)
- **Spec:** T4
- **Files:** `ecw/tutorials/t4.yaml`
- **Tests first:** passes the runner in both modes; stage 1 (D03): direction badge reads "lower is positive"; stage 2 (D04): switch to band (inside), expect a band whose edges are within the truth tolerance of ±0.860; checkpoint: single-threshold AUC of `road_angle` is about 0.5.
- **Done when:** `uv run pytest tests/e2e/test_tutorials.py -q -k T4`
- **Depends:** M11-T05

### [ ] M11-T10 T5 Honest evaluation (D17, D16)
- **Spec:** T5
- **Files:** `ecw/tutorials/t5.yaml`
- **Tests first:** passes the runner in both modes; stage 1 (D17): split with the bar, read the checks, evaluate on test once (expects `test_log.count == 1`), see the repeated-evaluation warning text without triggering it; stage 2 (D16): stability panel reads "Unstable"; checkpoints: Test TPR vs Validation TPR, the 95% threshold range.
- **Done when:** `uv run pytest tests/e2e/test_tutorials.py -q -k T5`
- **Depends:** M11-T05

### [ ] M11-T11 T6 Combining features (D06, D07, D08)
- **Spec:** T6
- **Files:** `ecw/tutorials/t6.yaml`
- **Tests first:** passes the runner in both modes; D06: fit logistic regression, read the comparison panel (verdict reports a gain), inspect coefficients in original units; D07: the feature with AUC ≈ 0.5 gets a negative weight; D08: verdict is "no significant gain" and the collinearity warning shows; checkpoints read the Δ and the verdict.
- **Done when:** `uv run pytest tests/e2e/test_tutorials.py -q -k T6`
- **Depends:** M11-T05

### [ ] M11-T12 T8 Messy data (D13)
- **Spec:** T8
- **Files:** `ecw/tutorials/t8.yaml`
- **Tests first:** passes the runner in both modes; the user resolves every validation warning (expects `findings.unresolved == 0`); checkpoints: number of rows dropped for missing labels (2), number of duplicate rows (15), what the −999 value is treated as after confirmation.
- **Done when:** `uv run pytest tests/e2e/test_tutorials.py -q -k T8`
- **Depends:** M11-T05

### [ ] M11-T13 User guide generation
- **Spec:** REQ-15-15 (user guide)
- **Files:** `ecw/docs_gen.py`, `ecw/cli.py` (`ecw docs`), `docs/USER_GUIDE.md`, `tests/unit/test_user_guide.py`
- **Tests first:** the generated guide contains one section per catalog metric with its six fields and one per shipped tutorial with its steps and takeaway; regenerating gives a file identical to the committed `docs/USER_GUIDE.md` (stale guide fails the test); no hand-written metric definitions appear outside the generated blocks.
- **Done when:** `uv run pytest tests/unit/test_user_guide.py -q`
- **Depends:** M11-T12

---

## M12 — Performance, cross-platform, release (§14, §15)

### [ ] M12-T01 Engine performance budgets
- **Spec:** REQ-15-02, REQ-15-03, REQ-15-04, REQ-15-05, REQ-14.1-08
- **Files:** `tests/perf/test_budgets.py`, `tests/perf/conftest.py`
- **Tests first:** (`perf`, pytest-benchmark, best of 5, on the CI runner class recorded in DECISIONS) at 10,000 rows × 40 features: ranking ≤ 1 s; logistic regression fit ≤ 2 s; rule search over all pairs ≤ 30 s; bootstrap B = 200 ≤ 2 s and B = 2,000 ≤ 20 s. Benchmarks are saved as JSON artifacts and compared with the previous nightly (regression > 25% fails).
- **Done when:** `nox -s perf`
- **Depends:** M6-T24, M4-T13

### [ ] M12-T02 Slider latency in the browser
- **Spec:** REQ-15-01, REQ-14.1-08 (traces)
- **Files:** `tests/perf/test_slider_trace.py`
- **Tests first:** (`perf`, `e2e`) Playwright trace of 50 slider moves: input → last DOM update ≤ 100 ms at 10,000 rows and ≤ 300 ms at 100,000 rows (D18 generated on demand), 95th percentile; the trace file is kept as an artifact.
- **Done when:** `uv run pytest tests/perf/test_slider_trace.py -q -m perf`
- **Depends:** M9-T25

### [ ] M12-T03 Memory at 100,000 rows
- **Spec:** REQ-15-08
- **Files:** `tests/perf/test_memory.py`
- **Tests first:** (`perf`) a server subprocess runs the scripted analysis on D18 (load, profile, ranking, threshold, split, LR, bootstrap B = 2,000, report data); peak RSS sampled with `psutil` every 50 ms stays ≤ 2 GB.
- **Done when:** `uv run pytest tests/perf/test_memory.py -q -m perf`
- **Depends:** M10-T09

### [ ] M12-T04 Determinism across runs and platforms
- **Spec:** REQ-15-11, REQ-14.1-03 (tolerance statement)
- **Files:** `tests/unit/test_determinism_golden.py`, `tests/golden/d17_analysis.json`, `scripts/update_golden.py`
- **Tests first:** the scripted D17 analysis run in two fresh processes gives bit-identical numbers (same platform); every number is within 1e-9 (absolute for rates, relative for coefficients and thresholds) of `tests/golden/d17_analysis.json`, which is written on Linux and checked on Windows and Linux in CI; the golden file is used only by this test (grep asserts no other test imports it, N57).
- **Done when:** `uv run pytest tests/unit/test_determinism_golden.py -q` on both OSes
- **Depends:** M8-T15

### [ ] M12-T05 Full D17 path, cross-browser
- **Spec:** REQ-14.6-02, REQ-14.1-06, REQ-15-09 (browsers)
- **Files:** `tests/e2e/test_full_path.py`, `tests/e2e/conftest.py`
- **Tests first:** parametrized over Chromium and Firefox: load D17 → map → profile → threshold at FPR 1% → split → logistic regression → evaluate on test → export HTML, PDF and JSON; every number in the exported JSON equals the API response for the session; headline numbers in the HTML and PDF equal the formatted API values; zero serious axe violations along the way; the run completes in guided mode without leaving the stepper.
- **Done when:** `nox -s e2e`
- **Depends:** M10-T10, M11-T10

### [ ] M12-T06 Security suite
- **Spec:** REQ-3-10, REQ-3-12, REQ-14.1-09, REQ-15-10
- **Files:** `tests/security/test_no_outbound.py`, `tests/security/test_csp_e2e.py`, `noxfile.py` (`security`), `.github/workflows/merge.yml`
- **Tests first:** the full-path E2E and all tutorials run with `ECW_NETGUARD=1` on the server and a Playwright listener on every browser request: the server's guard log is empty, every browser request URL has host `127.0.0.1`, and the PDF renderer's aborted-request list is empty; a deliberately injected `<img src="http://example.com/x.png">` (test-only route) is blocked by CSP and reported in the console — proving the check can fail; a CI job on Linux repeats `nox -s e2e` inside a container started with `--network none` (loopback only) and passes; no code path references an update or telemetry URL (static scan of the wheel for `http(s)://` outside the allowlist).
- **Done when:** `nox -s security`
- **Depends:** M12-T05

### [ ] M12-T07 Clean install on Linux and Windows
- **Spec:** REQ-3-01, REQ-15-09, REQ-15-10
- **Files:** `tests/e2e/test_clean_install.py`, `.github/workflows/merge.yml`
- **Tests first:** build the wheel; create a fresh venv; `pip install` the wheel (dependencies from a local wheelhouse, `--no-index`); with the network guard on, `ecw serve --no-browser` starts, `/api/health` answers, the static app loads, and the D17 walkthrough T1–T5 completes in Show-me mode against that install; the wheel contains the built frontend, fonts, `metrics.yaml`, tutorials and shipped datasets and no `node_modules`, tests or source maps; runs on `ubuntu-latest` and `windows-latest`.
- **Done when:** `nox -s clean_install` on both OSes
- **Depends:** M12-T06, M11-T12

### [ ] M12-T08 Versioning and migration
- **Spec:** REQ-15-16
- **Files:** `ecw/api/migrations.py`, `tests/api/test_migrations.py`, `tests/fixtures/sessions/v1/`
- **Tests first:** a v1.0.0 session fixture (created at the end of M11 and committed) loads in the current build with identical results; the migration registry has one function per schema step and a test that fails when `SCHEMA_VERSION` is bumped without a migration and a fixture; `ecw.__version__`, `pyproject` and the report's reproducibility section agree.
- **Done when:** `uv run pytest tests/api/test_migrations.py -q`
- **Depends:** M8-T02

### [ ] M12-T09 README and developer guide
- **Spec:** REQ-15-15 (developer guide), prompt §6
- **Files:** `README.md`, `docs/DEVELOPER_GUIDE.md`, `tests/unit/test_dev_guide_examples.py`
- **Tests first:** the developer guide's three worked examples — add a criterion, add a metric, add a model family — are extracted from the Markdown code blocks and executed by the test: the example criterion registers and is chosen by `choose`, the example metric passes the catalog consistency test, the example model family fits and exports; README commands for install, run and test are executed in the clean-install job (`ecw --version`, `ecw serve --no-browser`, `nox -s fast`).
- **Done when:** `uv run pytest tests/unit/test_dev_guide_examples.py -q`
- **Depends:** M12-T07

### [ ] M12-T10 Release checklist and manual checks
- **Spec:** REQ-14.8-01..04, REQ-14.1-10, REQ-13-01, REQ-15-09 (Edge, Chrome, macOS)
- **Files:** `docs/RELEASE_CHECKLIST.md`
- **Tests first:** none automated. The checklist states, for each manual requirement, the procedure, the pass criterion and a sign-off line: five new engineers complete T1–T5 unaided (median time recorded; target about 45 minutes); ≥ 4 of 5 produce a D17 report with a target-FPR threshold in < 30 minutes; SUS ≥ 75 (questionnaire attached); ≥ 4 of 5 explain TPR, FPR and precision correctly after T1–T3 (rubric attached); smoke run on Edge and Chrome, latest two versions; macOS best-effort smoke; screenshot review of every screen state signed off.
- **Done when:** `docs/RELEASE_CHECKLIST.md` exists and `scripts/check_traceability.py` finds a checklist anchor for every `manual` row
- **Depends:** M12-T07

### [ ] M12-T11 Nightly suite and final review
- **Spec:** REQ-14.1-02 (nightly), REQ-14.1-04, prompt §6
- **Files:** `.github/workflows/nightly.yml`, `docs/PROGRESS.md`, `docs/TRACEABILITY.md`
- **Tests first:** `nox -s nightly` runs Hypothesis with 5,000 examples, all `statistical` tests (S1–S14, S17) and all `perf` tests, and passes; `scripts/check_traceability.py --release` reports every v1 row `passing` or `manual`; an independent reviewer subagent is given the full spec, the matrix and the repository and its findings are either fixed or recorded with a reason in PROGRESS.
- **Done when:** `nox -s nightly && uv run python scripts/check_traceability.py --release`
- **Depends:** M12-T01..T10
