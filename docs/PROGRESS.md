# ECW — Progress

One section per milestone: what was built, test counts, coverage, deviations, open issues, and the verification output.

## M0 — Scaffold, tooling, offline harness (2026-11-20)

**Built.** Python package `ecw` (`core`, `synth`, `api`, `report`) with `ecw --version`; uv-managed Python 3.11 environment; ruff, mypy strict, pre-commit; nox sessions mirroring every §14.1 level; GitHub Actions workflows (commit, merge, nightly; Linux and Windows) that call only nox; import-boundary tests; a process-wide network guard active for every test; purpose-keyed seed derivation (`ecw.core.rng`); a traceability checker that derives row status from the plan; React 18 + TypeScript strict frontend scaffold built by Vite into `ecw/api/static`, with the Inter font bundled locally and a check that the bundle contains no external URL.

**Tests.** 103 Python tests pass, 1 skipped (`sendmsg` does not exist on Windows); 1 Vitest test; 11 static-asset checks after the build. Engine coverage: line 100%, branch 100% (18 statements in `ecw.core`). Traceability: 376 rows, 0 problems; 3 rows passing, 15 in progress.

**Hand check (M0-T02).** A scratch module with an untyped function made `mypy` fail with `no-untyped-def`; the module was removed.

**Independent review.** One reviewer subagent (did not write the code) found 1 critical, 4 important and 7 minor issues. Fixed, each with a test seen failing first:
- Network guard bypasses on Windows: asyncio's Proactor connects and sends datagrams without raising audit events, and `gethostbyname`, `gethostbyaddr`, `getnameinfo` and `sendmsg` were not hooked. The guard now hooks those events and wraps the Proactor's `connect` and `sendto`.
- A blocked attempt that a library swallowed did not fail the test. An autouse fixture now fails any test that records an attempt, unless it is marked `netguard_probe`.
- The static-asset allowlist matched prefixes (it would have let `github.com` update checks and the Inter CDN through) and missed `ws://`, `wss://` and `//host` references. It now allows six exact strings.
- Workflows ran `playwright install` with Playwright not installed. The step is removed until M9-T01, and a test checks every `uv run <tool>` against `uv.lock`.
- The checker did not flag rows whose status disagreed with the plan; the coverage gate read "nothing measured" as 100%; the `security` session reported success with no end-to-end capture. All three fixed.

**Deviations.** See DECISIONS.md "Implementation rulings" (M0 rows).

**Open issues (deferred minors).**
- `child_seed` truncates seeds ≥ 2^64.
- ESLint bans only the bare `fetch` global; `window.fetch`, `XMLHttpRequest`, `WebSocket`, `EventSource` and `sendBeacon` are to be banned with the API client in M9-T02.
- Some guard tests are weak (the idempotence test checks the module's own counter; subprocess tests run without the guard).
- `socket.bind` is not hooked.
- CI workflows are unverified on GitHub until a remote exists, and Actions are pinned by tag, not SHA.
- `npm audit`: a moderate `minimatch` advisory in lint-only tooling.

**Verification output.**

```
$ uv run nox -s lint types fast frontend security
All checks passed!
103 passed, 1 skipped in 4.49s
ecw.core coverage: line 100.0% (min 90%), branch 100.0% (min 80%)
 Test Files  1 passed (1)
      Tests  1 passed (1)
11 passed in 0.07s
nox > * lint: success
nox > * types: success
nox > * fast: success, took 7 seconds
nox > * frontend: success, took 37 seconds
nox > * security: skipped (end-to-end network capture not implemented yet (M12-T06))
$ uv run python -m scripts.check_traceability
traceability: 376 rows, 0 problems
```

## M1 — Synthetic datasets and ground truth (2026-11-20)

**Built.** `ecw.synth`: a registry with one generator per v1 dataset (D01–D13, D16, D17, D18), each taking its own seeded stream; closed-form ground truth with SciPy only (`truth_math`); a truth.json schema, strict-JSON writer and reader; CSV/XLSX export; shipped copies of D01–D13, D16, D17 (CSV, XLSX, truth) and D18's truth, all at seed 20261120 (8.4 MB); `ecw synth <id>`; `scripts/build_synth.py` and `scripts/mc_d05_ap.py`. Nothing in `ecw.synth` imports `ecw.core`.

**Tests.** Fast suite: 240 passed, 4 skipped. Slow M1 suite (Monte Carlo cross-check of every truth value at up to 2,000,000 rows with scikit-learn, D18 CLI): 26 passed. A planted +0.005 error in an AUC formula was caught. Engine coverage unchanged (100% line and branch; the engine has only `rng.py` so far). Traceability: 376 rows, 0 problems.

**Independent review.** The reviewer re-derived every analytical value independently (SciPy and brute-force grids) and found all of them correct, including D08's combined AUC and D17's Bayes direction. It also regenerated every shipped file byte-identically. Fixed, each with a test seen failing first:
- `generate()` silently accepted unknown parameters and recorded them in the truth file. Generators now reject them; `separation` is implemented for D01, D03, D16.
- D17's per-cell 2% missingness left only 44% of rows complete. It is now 2% of rows with one missing value each.
- D05 stored only the population AP (0.2690), but S17 compares with Monte Carlo truth, and at 100 positives the estimator's expectation is 0.2769. Both are recorded.
- XLSX byte checks depended on the zlib build; they now compare unzipped content.
- Band features carried an ambiguous `auc: 0.5`; they now record `single_threshold_auc` and `band_score_auc`.
- D10's model prevalence and the V10 counting convention are now explicit, and D13's non-firing rules are checked on the data.

**Deviations.** DECISIONS.md, M1 rows.

**Open issues (deferred minors).**
- Monte Carlo checks are still missing for D11 `best_single_j`, D10 `linear_auc` and D17 `tpr_at_fpr_0.01`.
- `test_d08` compares a truth value with itself.
- The rule-accuracy Monte Carlo test is a no-op by construction.

**Verification output.**

```
$ uv run nox -s lint types fast
nox > * lint: success
nox > * types: success
240 passed, 4 skipped, 1 deselected in 36.77s
ecw.core coverage: line 100.0% (min 90%), branch 100.0% (min 80%)
$ uv run pytest tests/statistical tests/unit/synth -m slow -q
26 passed, 140 deselected in 104.71s (0:01:44)
$ uv run python -m scripts.check_traceability
traceability: 376 rows, 0 problems
```

## M2 — Ingestion, mapping, validation, profile (2026-11-20)

**Built.**
- `ecw.core.io`: CSV/TSV (encoding incl. UTF-16, delimiter and decimal-comma detection) and Excel (sheet picker, cached formula results, merged headers, .xls). Size, row and column limits are checked before parsing.
- `ecw.core.mapping`: column typing, label/positive/feature inference, and an immutable mapping.
- `ecw.core.validate`: V1–V12 plus mapping checks.
- `ecw.core.dataset`: handling policies for V5–V8, the prepared `Dataset`, a fingerprint, and a handling summary for the report.
- `ecw.core.profile`: summary, per-feature statistics, shared-bin histograms, KDE, box statistics and a clustered Spearman heatmap.
- `ecw.core.correlate`: fast masked pairwise correlations.

**Tests.** Fast suite: 410 passed, 4 skipped. Slow and perf: 3 passed (50 MB file; 200k×40 inference and validation; Spearman at 100k×40 with missing values). Engine coverage: line 96.8%, branch 92.7%. D13's findings equal its truth file exactly, from both the CSV and the XLSX.

**Independent review.** The reviewer confirmed D13, every validation boundary, E2/E3/E7 and the reader edge cases. Fixed, each with a test seen failing first:
- **Critical: Spearman cost.** It took 22 s at 100k×40 with 1% missing, and would take about an hour at 100k×500. Replaced by masked matrix correlations.
- **Validation re-parsed every cell about six times** (93 s at 200k×40). Each column is now parsed once.
- **The profile crashed at E8 magnitudes.** It now computes in scaled space.
- **Excel row IDs were renumbered past blank rows.** They are now sheet row numbers.
- **A damaged .xls raised an unhandled exception.**
- **UTF-16 files were read as garbage.**
- **A raw-case positive value gave zero positives.**
- **The fingerprint ignored the sheet and the sentinels.**
- **A stale mapping raised KeyError.**

**Deviations.** DECISIONS.md, M2 rows.

**Open issues (deferred minors).**
- Memory: every cell is held as a Python string, about 0.8 GB for a 72 MB file. The spec budget of 2 GB at 100k rows is checked in M12-T03.
- V7 is a heuristic: it misses sentinels inside the data range.
- `1.234,5` style numbers are not converted.
- Exact `label`/`class`/`gt` names should outrank `is_*` columns in label inference.
- V10 treats inf, N/A and empty cells as equal.
- Reader gaps: short ragged rows are padded silently; an Excel `sep=` line is ignored; two-row merged headers are not flagged.
- Two weak assertions in `test_extremes.py`.

**Verification output.**

```
$ uv run nox -s lint types fast
nox > * lint: success
nox > * types: success
410 passed, 4 skipped, 2 deselected in 45.00s
ecw.core coverage: line 96.8% (min 90%), branch 92.7% (min 80%)
$ uv run pytest tests/unit/io tests/perf -m "slow or perf" -q
3 passed, 53 deselected in 33.47s
$ uv run python -m scripts.check_traceability
traceability: 376 rows, 0 problems
```
