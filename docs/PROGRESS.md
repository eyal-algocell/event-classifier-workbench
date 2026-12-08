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

## M3 — Single-feature engine and metric catalog (2026-11-20)

**Built.**
- `ecw.core.roc`: midpoint threshold grid, confusion curves for both directions (optionally weighted), ROC points, AUC, partial AUC (McClish), PR curve and step-wise AP.
- `ecw.core.metrics`: every §6.3 count metric, KS, and deployment-prevalence adjustment.
- `ecw.core.catalog` with `data/metrics.yaml`: 19 entries, spec texts verbatim, a safe expression evaluator, and "your data now" lines.
- `ecw.core.format`: rates, CIs, counts, separating thresholds, and the plain operating-point sentence.
- `ecw.core.direction`, `ecw.core.rules` (threshold and band rules with exact text), and `ecw.core.band` (exhaustive band search, Pareto front).
- `ecw.core.criteria`: all 11 criteria, tie-breaking, unmet constraints, manual snapping and stepping.
- `ecw.core.ranking`: the ranking table and profile AUC/KS.
- `ecw.core.warnings`: contextual warnings.

**Tests.** Fast suite: 4,130 passed, 4 skipped. It includes R1–R4 against scikit-learn/SciPy on every shipped dataset plus 1,000 random cases each, and P1–P10. Perf smoke: ranking 40 features × 10k rows ≤ 1 s, and curve plus all criteria at 100k rows ≤ 0.3 s. Engine coverage: line 97.1%, branch 91.6%.

**Independent review.** The reviewer confirmed:
- AUC and AP agree with scikit-learn to 1e-12 over 3,000 random cases, including ±1e300, −0.0 and subnormals;
- pAUC is correct, including vertical segments crossing α and curves below the diagonal;
- the catalog texts are verbatim;
- band search matches brute force on 300 tied cases.

Fixed, each with a test seen failing first:
- `max_mcc` crashed on a constant feature.
- Unmet constraints were only partly detected (N12).
- Ranking pAUC ignored the target FPR (N17).
- Rule text could print NumPy's repr. A Hypothesis counterexample also showed a lower threshold printing as a rounding that merged two adjacent values.
- Band text was not exact and printed infinite edges as ±∞.
- Snapping could jump to "never true" inside the data range.
- A manual index out of range crashed.

**Deviations.** DECISIONS.md, M3 rows.

**Open issues (deferred minors).**
- Band search misses a band ending exactly on an adjacent-float value.
- Half-even rounding parity with JavaScript: add vectors in M9-T03.
- The catalog evaluator raises on extreme expressions (trusted YAML only).
- `confusion_curve` does not reject ±inf from direct callers.
- N14 manual-to-Youden fallback for searches belongs to M6.

**Verification output.**

```
$ uv run nox -s lint types fast
nox > * lint: success
nox > * types: success
4130 passed, 4 skipped, 2 deselected in 145.92s (0:02:25)
ecw.core coverage: line 97.1% (min 90%), branch 91.6% (min 80%)
$ uv run pytest tests/perf/test_engine_smoke.py -m perf -q
2 passed in 4.18s
```

## M4 — Uncertainty (2026-11-20)

**Built.**
- `ecw.core.ci`:
  - DeLong variance (midrank) and the AUC Wald CI;
  - the paired DeLong test;
  - Wilson intervals.
- `ecw.core.bootstrap`:
  - weight-vector resampling, stratified or grouped, seeded and cancellable;
  - fixed-threshold CIs via the binomial shortcut;
  - pAUC and TPR-at-FPR CIs;
  - the ROC band (vertical averaging);
  - the paired bootstrap.
- `ecw.core.stability`: threshold stability with a verdict, for both threshold and band forms.
- Ranking now carries AUC CIs and pairwise DeLong p-values, and a wide-AUC-CI warning.
- `scripts/calibrate_tolerances.py`: independent Monte Carlo calibration of the spec's provisional tolerances, frozen in truth.json.

**Tests.** Fast suite: 4,778 passed. Statistical suite (S1–S7, S13, S14, S17, paired null rate, stability verdict): all pass (the reviewer's full run: 37 passed in 598 s). Perf: B = 200 panel at 10k rows under 2 s, B = 2,000 under 20 s, band stability under 2 s, cancel under 200 ms. Engine coverage: line 96.6%, branch 90.6%.

**Calibrated tolerances (provisional in the spec, frozen here).** S4 0.185 (spec 0.15); S7 edges 0.185 (spec 0.10); S7 J 0.036 (spec 0.03). All are larger than the spec's provisional values. The independent reviewer judged the freeze a faithful application of §14.4. Details and caveats are in DECISIONS.md.

**Independent review.** The reviewer confirmed:
- the DeLong midrank formulas;
- the paired covariance;
- Wilson against statsmodels;
- the binomial shortcut's exact equivalence to the stratified bootstrap;
- that TPR-at-FPR is consistent with N12;
- the ROC band invariants;
- that the D04 calibration grid adds negligible error.

Fixed, each with a test seen failing first:
- Grouped resamples that lose a class crashed three functions.
- Band-mode stability ran at 5.2 s against a 2 s budget and could not be cancelled.
- The calibration gate was described as N55's bound; it is now documented as a same-sample sanity check.
- Two plan deviations had no ruling.
- Verdict text could print "inf".
- B = 200 was not a prefix of B = 2,000 for FPR.

**Open issues (deferred minors).**
- A small threshold bias from zero-weight rows.
- S13 checks the KS distance only at midpoints.
- The S4/S7 checks have low power.
- R5's published-example fixture (pROC) is still to be added (N54).

**Verification output.**

```
$ uv run nox -s lint types fast
nox > * lint: success
nox > * types: success
4778 passed, 4 skipped, 4 deselected in 217.48s (0:03:37)
ecw.core coverage: line 96.6% (min 90%), branch 90.6% (min 80%)
$ uv run pytest tests/unit/test_review_m4.py tests/perf/test_bootstrap_smoke.py -m perf -q
3 passed, 7 deselected
$ uv run pytest tests/statistical/test_stability_verdict.py tests/statistical/test_s04_s17.py -m statistical -k "stable or s4 or s7"
4 passed
```

## M5 — Splits, checks, test lock (2026-11-20)

**Built.**
- `ecw.core.split`: stratified, random and grouped splits; the visual-bar config with 5% snapping; k-fold over Train ∪ Validation; per-part summaries and histograms.
- `ecw.core.split_checks`: minimum class counts, prevalence drift, KS feature drift with Holm correction, group leakage, cross-part duplicates.
- `ecw.core.testlock`: the logged, append-only gate for every Test number.
- `ecw.core.split_history`: split versions with an active pointer.
- `ecw.core.parts`: which rows each screen uses.

Time-ordered and manual modes raise "not available in this version" (v2).

**Tests.** Fast suite: 936 passed. That covers M0–M5; the count fell because seeded reference cases now run in blocks. P11–P13 are covered by Hypothesis. Engine coverage: line 96.7%, branch 90.2%.

**Independent review.** The reviewer probed 20,000 random typed-share splits and found no P12 violation. Holm, KS-vs-N28, P13, and the lock's behaviour when the evaluator fails were also confirmed. Fixed, each with a test seen failing first:
- Grouped k-fold could make empty or one-class folds.
- The test log's split version was a free integer not tied to the history, and there was no active pointer for undo.
- Logged results could be changed after the fact, and the log was not JSON-safe.
- Prevalence 0 crashed the checks, and empty parts were reported as "pass".
- −0.0 was not matched as a duplicate of 0.0.
- NaN shares and an unvalidated k were accepted.
- `test_reused` was a bare string instead of a catalogued warning.

**Open issues (deferred minors).**
- Grouped split shares drift with one huge group.
- `resolve(MODELS)` gains its CV option with M6.
- P12's test uses 5%-step shares; the reviewer's probe covered typed shares.

**Verification output.**

```
$ uv run nox -s lint types fast
nox > * lint: success
nox > * types: success
936 passed, 4 skipped, 4 deselected in 228.41s (0:03:48)
ecw.core coverage: line 96.7% (min 90%), branch 90.2% (min 80%)
```

## M6 — Models (2026-11-20)

**Built.**
- `ecw.core.preprocess`: Train-only transforms (log, signed sqrt, clip), median imputation, z-scores, missing indicators, interactions and squares.
- `ecw.core.models`: logistic regression (L2/L1/elastic net) and LDA; separability and collinearity diagnostics; C tuning on Validation or k-fold; `fit_and_freeze`, which picks the threshold on Validation and freezes it; trees exported as AND/OR rules.
- `ecw.core.deploy`: the deployable original-unit linear form, plus coefficient rounding with its effect on the metrics.
- `ecw.core.rule_model` and `rulesearch`: two-feature AND/OR rule search.
- `ecw.core.selection`: manual order, L1 path, forward stepwise.
- `ecw.core.export`: the JSON definition (schema), load, and a dependency-free Python snippet.
- `ecw.core.compare`: baseline comparison table and the verdict sentence.
- `ecw.core.twofeature`: data for the two-feature view, plus manual boundaries.

**Spec stop (S12).** Greedy CART depth 2 solved D10 (XOR) in only 8% of replications. On the user's ruling, depth 2 now uses an exhaustive optimal search (DECISIONS M6-T10) and reaches validation AUC > 0.90 in 200/200. Depths 3–4 still use CART.

**Tests.** Fast suite: 1104 passed. Engine coverage: line 97.0%, branch 90.5%. The fast suite now runs under pytest-xdist; on Python 3.11 with coverage it had reached 5:13 and now takes 2:33. S8–S12 tolerances are calibrated and frozen (DECISIONS, tolerance tables).

**Independent review.** No critical findings. The reviewer confirmed:
- the original-unit form against the transformed model, to 2e-14;
- an exact JSON and snippet round-trip;
- depth-2 optimality against their own weighted brute force: 72/72 across class weights and min_leaf values;
- no use of Test during fitting.

Fixed, each with a test seen failing first:
- The two-feature boundary was wrong or empty for models that are not linear in the plane. It now uses contour segments.
- Model warnings (separation, non-convergence, collinearity) were dropped from fit results.
- C tuning ignored `class_weight`.
- All-NaN Train columns broke tree export and clipping.
- Minors:
  - CV tuning now fits preprocessing per fold.
  - log(0) is treated as missing in both the app and the snippet.
  - Exporting an unfrozen model is refused.
  - The verdict no longer says "0 more".
  - Tuning refuses a single-class Validation set.
  - Three tests took their expected values from the code under test; they now use scikit-learn, `%g` formatting and a hand-built model.
  - Fixed a stale traceability reference.

**Open issues (deferred minors).**
- Out-of-domain log values on Validation/Test are read as missing without a user-facing note. The UI note is due in M9.
- The verdict and two-feature view UI is due in M9.

**Verification output.**

```
$ uv run nox -s lint types
nox > * lint: success, took a second
nox > * types: success, took 2 seconds
$ uv run nox -s fast
1104 passed, 4 skipped in 153.80s (0:02:33)
ecw.core coverage: line 97.0% (min 90%), branch 90.5% (min 80%)
$ uv run nox -s slow
46 passed, 1118 deselected in 658.16s (0:10:58)
nox > Session slow was successful in 11 minutes.
$ uv run python scripts/check_traceability.py
traceability: 376 rows, 0 problems
```

## M7 — Error table and slices (2026-11-20)

**Built.**
- `ecw.core.errors`:
  - `score_margin`: signed margins for threshold rules, bands, linear models and rule lists.
  - `error_table`: FP / FN / near-miss / all tabs, sorted by |margin|, with features and metadata, and gated by the Test lock.
  - `contributions`: per-term bars, where imputed values contribute 0.
  - `error_csv`: UTF-8 with BOM, repr precision, and a formula-injection guard on cells and header.
- `ecw.core.slices`: decile slices behind a `SliceProvider` protocol, ready for v2 metadata slices. Each slice gets Wilson CIs and the N40 flags; slices with fewer than 20 events of either class are greyed.

**Tests.** Fast suite: 1150 passed. Engine coverage: line 97.0%, branch 90.5%. Expected values are worked out by hand; the Wilson CIs are checked against statsmodels.

**Independent review.** No critical findings. The reviewer confirmed:
- margin signs and predictions for every model type, including infinite band edges;
- sort order, δ, row-id mapping, BOM and precision;
- the exact sum identity for contributions.

Fixed, each with a test seen failing first:
- **Test lock.** Test rows unlocked on a config-name match alone. The check now also requires the same configuration contents and the same split version.
- **Part names.** `"Test"` or `" test "` bypassed the lock. Part names are now normalized, and unknown parts are refused.
- **CSV header.** Header names skipped the formula guard.
- **Minors.**
  - Added LF to the guard characters.
  - pd.NA and NaT now export as empty cells.
  - Row counts and `train_std` are validated.
  - An unfrozen linear model is refused.
  - Margins no longer come out as −0.0.
  - `format_sig3` handles ±∞.
  - The contribution identity is now tested on a fitted model with a log transform, missing indicators and imputation.

**Rulings.** DECISIONS M7-T01, M7-T02 and M7-T04. The plan says imputed values contribute 0 and that the bars sum to score − score(μ). Both cannot hold for a row with a missing value, so imputed-contributes-0 wins.

**Open issues.**
- `error_table` trusts the caller to pass the rows of the named part. The M8 API must derive the rows from the part.
- Prefixing numeric-looking text such as `-5` changes how it reads in a spreadsheet; this follows the plan.

**Verification output.**

```
$ uv run nox -s lint types
nox > * lint: success
nox > * types: success, took a second
$ uv run nox -s fast
1150 passed, 4 skipped in 129.32s (0:02:09)
ecw.core coverage: line 97.0% (min 90%), branch 90.5% (min 80%)
$ uv run nox -s slow
46 passed, 1164 deselected in 732.50s (0:12:12)
nox > Session slow was successful in 12 minutes.
$ uv run python scripts/check_traceability.py
traceability: 376 rows, 0 problems
```

## M8 — API, sessions, state (2026-11-21)

**Built.** All routes are under `/api`; everything is served on 127.0.0.1 only.
- `ecw.api.app` and `security`: the app factory, and security middleware with:
  - loopback clients only;
  - Host check against DNS rebinding;
  - same-origin Origin check;
  - strict CSP and security headers;
  - no CORS.
- `ecw.api.session` and `migrations`: one folder per session under `ECW_HOME`, with atomic writes, a `.bak` copy of the previous good save, schema migrations, and refusal of sessions from newer versions.
- `ecw.api.state`: undoable config plus an append-only log, a revision guard (atomic under a lock), and a cache keyed by the config each result depends on.
- `ecw.api.workspace`: the active session and its data, split and Train view.
- Routes:
  - dataset: raw-body streaming upload, sheet choice, synthetic datasets, mapping;
  - profile, ROC, ranking, threshold, split;
  - models: fit, comparison, logged test evaluation, JSON and Python export;
  - uncertainty: B = 200 inline, B = 2,000 as a background task;
  - rule search as a background task;
  - errors with CSV export, slices, two-feature view, manual boundaries;
  - catalog, explanations, synthetic list;
  - sessions: list, open, save, undo, redo, seed.
- `ecw.api.tasks`: one worker thread with progress, cancel and supersede.
- `ecw.api.autosave`: retries failed saves every 30 s.
- `ecw.api.server` and `ecw serve`: picks the port, binds the socket to 127.0.0.1 itself, opens the browser.
- `ecw.core.exceptions.EcwError`: every user-facing core error declares a code, an action and a status. Unexpected errors answer 500 `internal`; the traceback goes only to `ECW_HOME/logs`.
- Dependencies: fastapi and uvicorn; httpx and psutil for testing. python-multipart was dropped (DECISIONS M8-T04).

**Tests.** Fast suite: 1347 passed. Engine coverage: line 97.1%, branch 90.9%. Slow and statistical: 47 passed, including the two-process determinism test (every endpoint byte-identical apart from timestamps). The threshold latency budget is met at 10k and 100k rows.

**Independent review.** It found 4 critical, 3 important and several minor problems, all fixed with tests seen failing first (`tests/api/test_review_m8.py`):
- **C1:** `part="all"` exposed Test rows after a split. It is now locked, and the ranking uses Train rows.
- **C2:** the sheet route could reset the session (log, undo stack, split versions). It now answers only while a workbook waits for a sheet.
- **C3:** part-derived caches ignored the split and seed, so thresholds were chosen on stale rows and results depended on cache history. Every such cache key now includes the active split and the seed.
- **C4:** undo after a replacing split confirm broke the session with 500 errors. Replaced versions now stay resolvable.
- **I1:** the revision guard was not atomic. It now runs under a lock.
- **I2:** Origin accepted any loopback port. It must now be the same origin, and uploads must be octet-stream.
- **I3:** Test error rows were checked on the model config alone. The check now also requires the data fingerprint, split and seed.
- **Minors:** inputs that caused 500s now answer 422; long upload names are shortened (and kept within the Windows path limit); no orphan session folders; upload parsing runs off the event loop; the save-failure note keeps response headers; finished tasks are pruned.

**Environment note.** McAfee (`mc-sec-plugin-x64.dll`) and Nahimic (`AudioDevProps2.dll`) are injected into every process on this machine. They cause occasional faulthandler "access violation" dumps at random Python frames, and rare whole-process freezes with no stack dump (two freezes and one terminated fast-suite run across about 60 runs). Each affected run was repeated and passed; no failure was ever tied to ECW code. CI runners do not have these DLLs.

**Open issues.**
- The UI for every endpoint is due in M9.
- The out-of-domain log-value note (from M6) is due in M9.

**Verification output.**

```
$ uv run nox -s lint types
nox > * lint: success, took a second
nox > * types: success, took 6 seconds
$ uv run nox -s fast
1347 passed, 4 skipped in 132.29s (0:02:12)
ecw.core coverage: line 97.1% (min 90%), branch 90.9% (min 80%)
$ uv run pytest tests/perf/test_threshold_latency.py -m perf -q
2 passed in 5.37s
$ uv run nox -s slow
47 passed, 1363 deselected in 519.62s (0:08:39)
nox > Session slow was successful in 9 minutes.
$ uv run python scripts/check_traceability.py
traceability: 376 rows, 0 problems
```

## M9 — Frontend (2026-11-24)

**Built.** A React + TypeScript single-page app, bundled locally into `ecw/api/static` and served by `ecw serve` on 127.0.0.1. It has no CDN assets or outbound requests, and the CSP is unchanged (`style-src 'self'`; theme tokens are a generated stylesheet).
- **Shell:**
  - top bar: dataset, split, seed, autosave indicator, Undo/Redo, Save, Generate report, Expert toggle, theme;
  - left rail: the six steps with empty/done/warning states;
  - canvas, explanation drawer and status strip.
- **One shared store** (`state/store.ts`):
  - per-kind request sequencing, so stale answers are dropped;
  - a commit queue that records each new revision before the next commit goes out;
  - an epoch that makes views refetch;
  - `useApi` returns data only for the dependencies it was fetched with.
- **Screens:**
  - Home;
  - Load and map (mapping, handling, findings);
  - Profile;
  - Single feature: ranking, distribution with threshold/band, ROC/PR, cards, confusion matrix, criterion picker with deployment prevalence, stability panel;
  - Split: shares, checks, per-part histograms, seed;
  - Combine: feature selection, L1 path and stepwise, logistic/LDA/tree/rule search, comparison and verdict, Test gate and log, rounding, export, two-feature view with manual boundaries, error table, slices.
- **Explanation drawer:** pinned in guided mode. It shows the six catalog fields, with live "your data" counts from `/api/explain`. A warning registry feeds badges and the drawer.
- **Guided and expert modes:**
  - **Guided:** a linear stepper; Next waits for results and for acknowledged warnings (logged in `acknowledged_warnings`).
  - **Expert:** free navigation, badge-only warnings and compact density.
  - `ui_mode` is a preference: saved with the session, but outside undo and with no revision bump.
- **Undo/redo:** buttons and Ctrl+Z / Ctrl+Shift+Z go through the commit queue.
- **Autosave indicator:** Saved / Saving… / Not saved — action, driven by the server's `save_failed` report.
- **Empty, loading and error states** on every M9 screen, including the startup state. An error boundary renders inside the canvas.
- **Accessibility:** axe-clean, keyboard-operable, and the chart grid reflows to 3/2/1 columns.
- **API additions:**
  - `GET /api/dataset`, `PUT /api/handling`, `POST /api/distribution`, `POST /api/band`, `PUT /api/settings`;
  - `PUT /api/session/mode`, `POST /api/warnings/ack`, and `config` in `GET /api/session`;
  - explain counts, selection L1/stepwise, rule models, comparison curves, rounding;
  - the threshold that `/api/uncertainty` was computed at;
  - the log-transform out-of-domain note (from M6): a model warning for Validation, and a count in Test evaluations;
  - test-only flags `delay_ms` / `fail` / `corrupt` (only with `ECW_TEST_MODE=1`).

**Tests.**
- Fast suite: 1388 passed. Engine coverage: line 97.2%, branch 91.0%.
- Vitest: 43 passed.
- Statistical: 43 passed.
- E2e (Playwright, real `ecw serve`, no mocked responses): 141 passed, including 6 regression tests for the review findings.
- Screenshots of every UI task are in `tests/e2e/screenshots/M9-T*` (71 files), and I reviewed each one.
- Linked-state latency on D17 padded to 10,000 rows: median 92.6 ms, p95 102.9 ms over 30 moves (budget: median ≤ 100 ms).

**Independent review.** A reviewer that did not write the code read the M9 diff. It reported 1 blocker, 9 should-fix and 3 nits. I confirmed every finding by tracing the code path, fixed each one, and added `tests/e2e/test_review_m9.py`:
- **Blocker:** guided Next could stay disabled for good after a drag. A commit that superseded an unanswered move never cleared `loading`.
- Views kept the previous feature's data under the new title.
- The band mode select did not recompute the band, and undo in band form left the undone band on screen.
- The criterion picker showed a criterion that was not in effect. Guided Split and model fitting sent hidden expert choices.
- Queued commits could go out with a stale revision. Load-and-map writes were not queued (the first fix commit claimed they were; `cd00bfb` actually queues them).
- Another session inherited the previous analysis.
- A refined (B = 2,000) result outlived its threshold.
- **Nits:** guided-step bypasses; "Saved" shown while a write was still in flight; a test polling without a timeout.
- **Caveat:** the regression tests pass on the fixed code. I did not run them against the pre-fix build to see each one fail first.

The full run after the fixes found three regressions caused by the fixes themselves, all fixed in `adb4907`:
- Tab out of a manual-boundary handle committed a boundary.
- Every commit blanked the ROC band until the new bootstrap arrived; latency median was 1.17 s.
- A step clicked while the session was opening was overridden.

It also found two test races, fixed in `7806407`.

**Open issues.**
- **Pre-existing perf failure, not from M9:** `tests/perf/test_ingest_perf.py::test_infer_and_validate_200k_by_40` takes 24.8–25.4 s against a 15 s budget, on this branch and on `main` alike. M9 changes no ingest code, and M8's verification ran only the threshold-latency perf test. I did not loosen the budget; the cause needs investigating.
- **Report screen:** M10-T09. Its empty, loading and error states, and its axe checks, join `test_states.py` and `test_a11y.py` there (DECISIONS M9-T22).
- **Firefox:** e2e runs on Chromium only. Firefox is not installed; installing it is about an 80 MB download that needs the user's OK.
- **Latency margin:** the linked-state latency at 10,000 rows has a small margin on this machine (median 92.6 ms against a 100 ms budget). The server answers in 11–28 ms; the rest is React rendering of the Single feature screen.
- **Step progress:** Profile and Single feature progress is kept per browser in localStorage (DECISIONS M9-T20).

**Verification output.**

```
$ uv run nox -s lint types
nox > * lint: success
nox > * types: success
$ uv run nox -s fast
1388 passed, 1 skipped in 238.40s (0:03:58)
ecw.core coverage: line 97.2% (min 90%), branch 91.0% (min 80%)
$ uv run nox -s frontend
Test Files  7 passed (7)
     Tests  43 passed (43)
11 passed in 0.11s
nox > Session frontend was successful in 3 minutes.
$ uv run nox -s statistical   # on cd00bfb; later commits add no statistical code
43 passed in 1136.31s (0:18:56)
$ uv run nox -s perf
1 failed, 9 passed in 85.93s   (test_infer_and_validate_200k_by_40: 24.8 s > 15 s; same on main)
$ uv run nox -s e2e
141 passed in 2295.10s (0:38:15)
nox > Session e2e was successful in 38 minutes.
$ uv run python scripts/check_traceability.py
traceability: 376 rows, 0 problems
```

## M10 — Report (2026-11-28)

**Built.** The report in HTML, PDF and JSON, plus the Report screen. Every number comes from the same route functions the screens call.
- **Data model** (`ecw/report/data.py`): ten sections in spec order. Page 1 recommends the configuration last evaluated on Test. Before any Test evaluation, it recommends the best Validation model, or the committed feature (DECISIONS M10-T02).
- **Sentences** from YAML templates, with numbers formatted by the UI rules (user ruling, M10-T03).
- **Caveats** in a fixed priority order, at the top of page 1.
- **SVG charts:** byte-identical across runs; titles state the finding; `data-tip` tooltips.
- **HTML:**
  - self-contained, with the font, style and script inline;
  - author notes are marked and escaped;
  - the glossary lists only the metrics the report uses;
  - a strict CSP meta, so the file loads nothing even in an ordinary browser.
- **PDF:**
  - printed by an offline Chromium with networking blocked;
  - pypdf stamps the running header and page numbers, using the outline to map pages to sections;
  - one shared browser per server process, with a fresh context per report (user ruling, M10-T11);
  - a dead or hung Chromium is replaced on the next export.
- **JSON:** every tagged number with its raw value, the same glossary, and the reproducibility block.
- **Report screen:**
  - a preview rendered as PNGs of exactly the exported HTML;
  - toggles for sections 4, 6, 7 and 9 only;
  - a note per section;
  - HTML/PDF/JSON exports;
  - empty, loading and error states (added to `test_states.py`).
- **API:** `POST /api/report` (HTML/JSON directly; preview/PDF as tasks) and `GET /api/report/file/{token}`. The file is deleted after download, and a job fails with `session_changed` if the session or revision moved since the request.

**Tests.**
- Fast suite: 1394 passed. Engine coverage: line 97.2%, branch 91.0%.
- Report: 87 passed. This includes `test_numbers_match.py`, which rebuilds every number from public API calls for D01, D05 and D17 and checks the HTML, JSON and PDF against it, plus page 1's rule box.
- Vitest: 43 passed.
- Statistical: 43 passed.
- E2e: 146 passed after the fix below.
- Report latency (`tests/perf/test_report_perf.py`, D17): within HTML ≤ 5 s and PDF ≤ 20 s.
- Layout snapshot: `tests/report/snapshots/d07_standard.skeleton.txt`, created in M10-T10. I rewrote it once with `--snapshot-update` after the review fixes. The diff is the intended one: the CSP meta, `data-metric` on the operating-point figures, and the AP glossary entry.
- Screenshots: `tests/e2e/screenshots/M10-T09` and `M9-T22/report-{empty,loading,error}.png`. I reviewed them, along with the M9 screenshots this run changed (timing and rendering noise only).

**Independent review.** A reviewer that did not write the code read the M10 diff. It reported 19 findings. I fixed 17 in `ac1c320`, with regression tests in `tests/report/test_review_m10.py` (10 tests):
- **Blocker:** label values with a dot (`1.0`/`0.0`) broke the report's number paths. Class counts are now a list.
- A band committed without a threshold crashed threshold, uncertainty, Test evaluation and the report. These routes now fall back to the default threshold.
- Page 1 paired Test numbers with a rule retuned after the evaluation. It now shows the evaluated rule, and a new caveat, `changed_since_test`, leads the list.
- The operating-point feature was looked up only among the top 10 of the ranking.
- Queued report jobs read whichever session was active when they ran.
- Exported PDFs were never deleted.
- A Chromium that died after starting broke PDF export until the server restarted.
- AUC and AP from chart titles were missing from the glossary, and the JSON glossary could differ from the HTML one.
- A new `small_counts_test` caveat flags Test numbers that rest on few events.
- Missing labels were counted as false events in the data sentence.
- The exported HTML had no CSP.
- Report screen: a superseded preview showed an error, and Retry did not repeat the failed action.
- Tests: the traversal test never reached the route; an unknown note key got the wrong error; the unstable-threshold caveat test took its expected value from the report's own data.
- **Not changed:**
  - The process-wide TMP setting for Chromium (documented in `ecw/report/pdf.py`).
  - Committed bands: see Open issues.
- **Caveat:** as in M9, I did not run the regression tests against the pre-fix build.

The full run after the fixes found one test race: `walk_to` waited out a 15 s click after a warning disabled Next. It now clicks with a 2 s timeout inside its retry loop. `test_split_screen.py`: 9 passed.

**Open issues.**
- **Committed bands are not the operating point** (DECISIONS "M10 review"). Since M6, a committed band is stored, but Test evaluation, errors, export, uncertainty and the report use the threshold rule. This needs a ruling from the user.
- **Pre-existing perf failure:** `test_infer_and_validate_200k_by_40` took 20.8 s against a 15 s budget (from M9; a linked session is investigating). The budget is unchanged.
- **Report fonts:** symbols outside Inter's Latin subset fall back to a system font.
- **Tiny CI bounds** print at full length (e.g. `0.000000000000000139`) in the slices table. This is the existing CI formatter, the same as on the Combine screen.
- **Firefox:** e2e runs on Chromium only.

**Verification output.**

```
$ uv run nox -s lint types
nox > * lint: success          (37 s)
nox > * types: success         (50 s)
$ uv run nox -s fast
1394 passed, 1 skipped in 248.93s (0:04:08)
ecw.core coverage: line 97.2% (min 90%), branch 91.0% (min 80%)
$ uv run nox -s frontend
 Test Files  7 passed (7)
      Tests  43 passed (43)
11 passed in 0.10s
$ uv run nox -s report
87 passed in 509.86s (0:08:29)
$ uv run nox -s statistical
43 passed in 644.95s (0:10:44)
$ uv run nox -s perf
1 failed, 10 passed in 116.72s   (test_infer_and_validate_200k_by_40: 20.8 s > 15 s; pre-existing)
$ uv run nox -s e2e
2 failed, 144 passed in 3449.63s (0:57:29)   (test_split_screen: walk_to click race)
$ uv run pytest tests/e2e/test_split_screen.py -q -m e2e   # after the walk_to fix
9 passed in 218.31s (0:03:38)
$ uv run python scripts/check_traceability.py
traceability: 376 rows, 0 problems
```


## Bands — a committed band is the operating point (2026-11-28)

**Ruling.** The user ruled "Yes, wire bands in" on the M10 open issue (DECISIONS "Bands"). Since M6, a committed band was stored, but every downstream consumer used the threshold rule. Now a committed band is the feature's operating point everywhere. REQ-5.1-10.

**Changes.**
- **API:**
  - `GET /api/operating-point` returns the committed band or the threshold. `GET /api/threshold` still returns the threshold form.
  - `POST /api/band/clear` is an undoable commit, and returns 409 `no_band` when there is nothing to clear.
  - A threshold commit replaces the whole feature entry, so a stored `band` key always means the band is active.
  - Results carry a `point` string, `threshold:…` or `band:…`.
- **Consumers:** Test evaluation and saved configs, errors, uncertainty, and the report all use the band rule. Uncertainty takes fixed CIs at the band prediction, and stability uses the Youden band.
- **Report:**
  - The histogram draws both band edges.
  - The classifier JSON says `kind: band` and `criterion: manual`.
  - The stability section is titled "Band stability".
  - The threshold-curve CI band is not drawn for a band point.
- **Single-feature screen:**
  - A reopened session shows the committed band in the band form.
  - Switching to Threshold clears the band first, then loads the threshold, and Ctrl+Z restores the band.
  - In band form, the criterion picker shows a note instead of Apply.
  - Bootstrap intervals are matched to the operating point.
- **Fix to a bug already in main:** clicking the open feature's ranking row cleared its result, and nothing reloaded it.

**Tests.**
- `tests/api/test_band_operating_point.py` (10 tests). Expected values are rebuilt from the stored upload with `ecw.core.split` and `BandRule` only.
- `tests/report/test_svg.py::test_histogram_draws_both_band_edges`.
- `tests/e2e/test_band_operating_point.py` (3 tests).
- RED was confirmed in a temporary worktree of main, where the 7 tests that did not depend on the new routes failed. The worktree was then removed.
- Screenshots: `tests/e2e/screenshots/BANDS/` was reviewed. The two `M9-T09/distribution-*` screenshots changed; I reviewed them.

**Independent review.** It reported 8 findings:
- Fixed:
  - the picker's Apply replaced the band;
  - `toThreshold` raced a queued band commit;
  - there were no intervals in band form;
  - the report stability title was wrong;
  - the accuracy-trap warning was missing for bands;
  - a stale band showed after switching features.
- Partly addressed: test gaps, with new tests.
- Changed in the report only: the band point was drawn with the threshold curve's CI band. The report no longer draws it; the screen ROC panel is unchanged (open issue below).

**Open issues.**
- In band form, the confusion-matrix sentence still says "At this threshold". This wording predates the band work.
- The screen's ROC panel still places the band's point on the threshold curve.
- Tiny CI bounds and Firefox are as in M10. The ingest perf test (`test_infer_and_validate_200k_by_40`) passed in this run, so its M9 failure looks load-dependent; the budget is unchanged.
- One coverage-instrumented `fast` run hung: a single xdist worker spun for 85 minutes. It did not happen again: the verbose rerun took 2:11 and the gated rerun took 3:07. Each verification session now runs under `timeout`.

**Verification output.**

```
$ uv run nox -s lint types
lint exit=0 (27 s)   All checks passed!
types exit=0 (26 s)
$ uv run nox -s fast
1404 passed, 1 skipped in 187.07s (0:03:07)
ecw.core coverage: line 97.2% (min 90%), branch 91.0% (min 80%)
$ uv run nox -s frontend
 Test Files  7 passed (7)
      Tests  43 passed (43)
11 passed in 0.07s
$ uv run nox -s report
88 passed in 260.50s (0:04:20)
$ uv run nox -s e2e
3 failed, 145 passed, 5 errors in 3382.33s (0:56:22)
  5 errors: teardown of the server fixture; proc.wait(timeout=10) after kill timed out under load
  3 failed: the leaked processes' ResourceWarnings, raised in the next tests
$ # fix: stop_server waits up to 60 s and always closes the pipe (tests/e2e/conftest.py)
$ uv run pytest -q -m e2e tests/e2e/test_errors_slices.py tests/e2e/test_home.py tests/e2e/test_report_screen.py tests/e2e/test_layout.py tests/e2e/test_modes.py tests/e2e/test_undo_save.py tests/e2e/test_band_operating_point.py
27 passed in 302.44s (0:05:02)
$ uv run nox -s statistical
43 passed in 348.57s (0:05:48)
$ uv run nox -s perf
11 passed in 55.78s   (the ingest budget test passed this run)
```

## M11 — Walkthrough and tutorials (2026-11-28)

**Built.** The walkthrough of spec §13: seven tutorials (T1–T6, T8) as YAML content, an overlay that runs them on the real screens, and a user guide generated from the catalog and the tutorials.
- **Tutorial files** (`ecw/tutorials/`):
  - The shape is defined by pydantic models, and `schema.json` is generated from them.
  - Errors name the file, the step (counted from 1) and the reason.
  - T7 and T9 are refused as v2 (N01).
  - Every target is checked against `frontend/src/tour/ids.gen.json`. `scripts/gen_tutorial_files.py` scans that list from the source; it expands the stepper template and lists patterns for per-item ids (`feature-*`, `ack-V*`, `sentinel-*`).
  - A checkpoint's `read` (selector plus pattern) records where the screen shows its answer.
- **Predicates** (N52):
  - Paths use names and integer indices, checked against a declared view schema when a file loads.
  - Operators: `equals`, `approx`, `in`, `contains`, `exists`, `gte`, `lte`.
  - Answers are read as displayed (`89.1%`, `1,000`, or `89.1` for a rate). There is no `eval`, which an AST test checks.
- **API** (`/api/tutorials`):
  - list, content, view, start, resume, pause, check, and the first-launch offer.
  - A run uses sandbox sessions under `<ECW_HOME>/sandbox`, with `sbx-` ids, never listed with the user's own.
  - Progress (tutorial, step, mode, sandbox session, screen) lives in `prefs.json` and survives a restart.
  - The server decides when a step passes. The view is built from the same route functions the screens call: ranking, operating point, Validation metrics, stability (refined once Refine has run), the Test log, models, the comparison, and Load findings.
  - Opening one of the user's sessions or uploading a file ends a run. Finishing or pausing returns to the user's session.
- **Overlay** (`frontend/src/tour/`):
  - One element is highlighted and the rest dimmed; pointer events pass through, so "Let me do it" works on the real screen.
  - The card is placed next to the target, inside the viewport.
  - "Show me" dispatches the step's action through the element's own event path (click, native value setter, keys, pointer drag on the threshold or a band edge), waits for a disabled target, and checks again until the screen has caught up.
  - A wrong answer gets the hint and another try.
  - Esc pauses (but not inside a field), and Home offers Resume.
  - The run is in guided mode, and the user's mode returns afterwards.
  - The first launch offers the walkthrough once.
- **Load screen:** acknowledgements are now logged with the session (`/api/warnings/ack`, step `load`). They survive a reload, and T8 can check them.
- **User guide:** `ecw docs` writes `docs/USER_GUIDE.md` from `metrics.yaml` and the tutorials; `--check` exits 1 when the file is stale.

**Tests.**
- `tests/unit/tutorials`: 92 tests (schema, predicates, generated files, the shipped set is exactly T1–T6 and T8).
- `tests/api/test_tutorials_api.py`: 31 tests. Expected checkpoint answers come from the datasets' truth files (D02's best feature, f_d30), not from the routes under test.
- `tests/unit/test_user_guide.py`: 5 tests.
- Vitest `frontend/tests/tour.test.tsx`: 8 tests.
- E2E:
  - `test_tour_engine.py`: 8 tests (highlight and dimming, both modes, hint, Esc and Resume, keyboard and axe, first launch, mode restore, leaving via your own session).
  - `test_tutorials.py`: 7 tutorials × 2 modes, plus the fixture tutorial × 2. The runner performs actions with real mouse and keyboard input and reads each checkpoint answer from the page.
  - `test_t2_keyboard.py`: all of T2 by keyboard; a page listener fails the test on any pointer or mouse-down event.
- Screenshots: `tests/e2e/screenshots/M11-T04` (step 1, checkpoint, hint, first-launch offer). I reviewed them.
- **Caveat:** several pieces were written together with their tests rather than RED-first: the runner logic (`TourRunner.ts`) and the tutorial-view additions for Validation, Test log, stability and per-1,000 counts. The rest was RED-first; the RED runs are noted in the commits.

**Independent review.** A reviewer that did not write the code read the M11 diff. It reported 12 findings. I fixed all 12 in `ff30bff`, with tests:
- **Blocker:** opening a recent session mid-run left the run active, so the user's next file went into the sandbox and replaced the run's session. Fixed on the server and in the frontend.
- **Blocker:** sandbox and user sessions of the same file got the same id. Sandbox ids now start with `sbx-`.
- Finishing a tutorial left the user in the sandbox.
- In expert mode, the acknowledgement boxes were missing, so T8 could not finish.
- "99" for "99%" was marked wrong.
- The stability checkpoint ignored Refine.
- Minor: a failed acknowledgement stayed ticked; Esc in a field paused the run; a race when advancing a step; a failed start left a run behind; API test answers came from the code under test; a test-mode tutorial could replace a shipped one; practice sessions were never cleaned up.
- A race found while testing the fixes: a click right after Resume could be overridden by Resume's navigation. The overlay now appears only once the session and screen are in place.

**Open issues.**
- Load acknowledgements now mark the Load step "done, with warnings" in the rail, as other steps already do, so a few M9 screenshots change.
- Tutorials in guided mode press Next between screens, as a learner must; T5 and T6 are long for that reason.
- In full-page screenshots the dimming stops at the viewport height (an artefact of the capture method).
- **Intermittent fast-suite hang** (coverage on, xdist): three of about seven coverage runs today stopped near 98% with one worker spinning. It occurred on the bands branch before M11 code existed. A diagnostic run with `-o faulthandler_timeout=240` passed, but logged a Windows access violation in one worker right after `tests/api/test_report_api.py::test_html_report` (the worker carried on), so the report/Chromium path is the lead. Every verification session now runs under `timeout`, so a hang fails instead of stalling. Not yet fixed.
- **Responsive screenshots:** with the height-settling capture, the M9-T24 single-feature screenshots now include the stability panel (300–400 px taller). The content is unchanged.
- **Carried from M10:** tiny CI bounds print at full length; Firefox is not covered.

**Verification output.**

```
$ uv run nox -s lint types
lint exit=0 (39 s)   types exit=0 (17 s)
$ uv run nox -s fast          # under `timeout 900`
first run: timed out at 900 s (one xdist worker stopped at ~98%; see Open issues)
rerun:     1532 passed, 1 skipped in 189.03s (0:03:09)
           ecw.core coverage: line 97.2% (min 90%), branch 91.0% (min 80%)
$ uv run nox -s frontend
 Test Files  8 passed (8)
      Tests  51 passed (51)
11 passed in 0.10s
$ uv run nox -s report
88 passed in 330.53s (0:05:30)
$ uv run nox -s e2e
174 passed in 2862.71s (0:47:42)
$ uv run nox -s statistical
43 passed in 363.66s (0:06:03)
$ uv run nox -s perf
11 passed in 69.73s (0:01:09)
$ uv run python scripts/check_traceability.py
traceability: 376 rows, 0 problems
```

## M12 — Performance, cross-platform, release (2026-11-29)

**Built.** The checks and fixes of spec §14 and §15 that make v1 releasable.
- **Engine budgets (T01):** pytest-benchmark, best of 5, at 10,000 rows × 40 features (D17). Measured against the budgets:
  - ranking 0.18 s (budget 1 s);
  - logistic regression with C tuning on all 40 features 0.45 s (budget 2 s);
  - rule search over all 780 pairs 2.9 s (budget 30 s);
  - bootstrap panel, including fixed-threshold intervals: B = 200 0.32 s (budget 2 s), B = 2,000 3.3 s (budget 20 s).
  - `nox -s perf` saves each run and fails on a slowdown over 25%.
  - Ingestion: mapping inference no longer trims every cell twice. 200k × 40 now takes 8.2 s (budget 15 s).
- **Slider latency (T02):** 50 browser slider moves, timed from input to the last of the six linked views, with a Playwright trace per size. p95 is 46–58 ms at 10,000 rows and 65 ms at 100,000 rows.
  - Two fixes the test found:
    - The ROC, PR and distribution panels are memoised on the curve.
    - A newer interactive bootstrap now cancels the one it replaces (409 `superseded`). The frontend retries a superseded request up to three times.
- **Memory (T03):** the whole path on D18 (100,000 rows), with B = 2,000 and the report, peaks at 0.90 GB (budget 2 GB).
- **Determinism (T04):** two fresh processes give bit-identical JSON. All 403 numbers of the scripted D17 analysis are within 1e-9 of `tests/golden/d17_analysis.json`.
- **Full D17 path (T05):** guided mode in Chromium and Firefox, moving on only with each step's Next button, through to the HTML, PDF and JSON export.
  - Every printed number equals the API's value formatted by the screen rules.
  - Every one of the JSON's ~144k numbers equals the API's value.
  - The PDF headline values match.
  - axe reports no serious violation on any screen.
- **Security (T06):**
  - `ECW_NETGUARD=1` refuses and logs every non-loopback connect, send and lookup in the server process.
  - The full path and every tutorial run under it with a browser-context request listener. The result: an empty guard log, every request to 127.0.0.1, and nothing blocked by the PDF renderer.
  - A deliberate attempt shows the guard catches it.
  - The source and the wheel contain no remote URL.
  - CI has an offline job.
- **Clean install (T07):** the wheel is built and installed into a fresh venv offline (`--no-index`). T1–T5 then run against the installed package.
- **Versioning (T08):** a frozen schema-v1 session fixture opens with the same results. Every schema step needs a migration and a fixture.
- **Docs (T09, T10):** README, developer guide, and `docs/RELEASE_CHECKLIST.md`. The checklist gives a procedure, pass criterion and sign-off for each manual requirement. `check_traceability` requires each manual row's anchor to exist in the checklist.
- **Nightly (T11):** `nightly.yml` runs the whole suite, including the browser budgets.

**Tests.**
- New: `tests/perf` (19), `tests/security` (49, split into an e2e and a non-e2e process because Playwright's event loop and the guard's `asyncio.run` tests can't share one), `tests/e2e/test_full_path.py` (× 2 browsers), `tests/e2e/test_clean_install.py` (10 via `nox -s clean_install`), `tests/unit/test_determinism_golden.py`, the session-migration tests, and Vitest `useApi.test.tsx` (3).
- Expected values come from outside the code under test: budgets from the spec, the golden file, the fixture's recorded results, and the public API mirror for the export.

**Independent review.** A reviewer that did not write the code read the M12 diff. It reported 7 defects, all fixed in `f0cfc36`:
- The outbound filter passed hosts such as `data.example.com`. It now decides on the scheme and compares the host exactly, listens on the whole browser context, and has a self-test showing it can fail.
- The wheel URL scan passed when no wheel existed. It now skips honestly, and also scans `.svg`/`.mjs`/`.cjs`/`.webmanifest` files, `ws(s)://` addresses and quoted protocol-relative addresses.
- The full-path test checked only a subset of the export. Now every JSON number must match the API, and printed numbers must be present.
- The logistic budget measured too few features, and the bootstrap panel lacked the fixed-threshold intervals.
- The slider p95 used the wrong rank.
- The supersede route test depended on a sleep. The frontend also showed `superseded` as an error instead of retrying.
- The session-fixture script could overwrite the frozen fixture. `/api/_test/outbound` attempted a connection even without the guard installed.

While verifying the fixes, the stability e2e test failed once: its direct `/api/uncertainty` call raced the screen's identical request and got 409 `superseded`. The test helper now retries the way the frontend does (3/3 clean reruns).

The e2e rerun then failed twice in the Report preview: the server's headless Chromium answered a slice screenshot with "Unable to capture screenshot". It recurred in 1 of 3 reruns of the report tests, so users would hit it too. `render_preview` now asks again for that one error, up to 3 attempts (`tests/report/test_preview_capture.py`, RED first); any other error still surfaces as before.

**Open issues.**
- **Undefined numbers in the JSON export:** a value that is undefined (printed "—", None in the API, e.g. a slice TPR with no positives) is omitted from the JSON `numbers` list rather than written as null. Changing it would change the export format, so it is left for the user's decision; the full-path test accepts absent or null. **Resolved 2026-12-07** (the user chose null; see below).
- **Manual release items** (`docs/RELEASE_CHECKLIST.md`) are not done: the usability sessions, SUS, the comprehension rubric, the Chrome/Edge/macOS smoke tests and the screenshot sign-off.
- **Clean install** has run locally only on Windows; Linux runs in CI. `nox -s fast` is not repeated inside `clean_install` (the same CI job runs `fast`).
- The golden file was written on Windows (DECISIONS); Linux equality is checked by CI.
- The v1 session fixture was frozen during M12, not at the end of M11, and before the T02/T03 engine changes; it still opens with identical results.
- The example metric in the developer guide is not run through the catalog consistency test.
- `ecw/api/testing.py` ships in the wheel; its routes exist only when `ECW_TEST_MODE` is set.
- An editable install can report stale version metadata until reinstalled.
- The 10,000-row slider p95 is sensitive to machine load; the margin is about 2×.
- **Intermittent hang with Windows access violations (carried from M11, now also seen outside xdist).** After the preview fix, `fast` timed out at 900 s and `report` timed out at 5400 s; the report run stopped around `test_pdf.py`/`test_pdf_renderer.py`. Both logs show "Windows fatal exception: access violation" in worker threads. An immediate rerun of each passed (the `fast` rerun still logged one access violation and carried on). The lead is still the in-process Chromium/PDF renderer path on Windows. Every session runs under `timeout`, so a hang fails rather than stalls. Not fixed; it needs its own investigation (Linux CI has not shown it).

**Verification output.**

```
$ uv run nox -s lint types
All checks passed!   types: successful
$ uv run nox -s fast          # under `timeout 900`
first run after the preview fix: timed out at 900 s (access violation; see Open issues)
rerun: 1593 passed, 2 skipped in 237.41s (0:03:57)
ecw.core coverage: line 97.2% (min 90%), branch 91.1% (min 80%)
$ uv run nox -s frontend    # before the preview fix (no frontend change since)
 Test Files  9 passed (9)
      Tests  55 passed (55)
11 passed in 0.09s
$ uv run nox -s report
first run after the preview fix: timed out at 5400 s (stopped in the PDF tests; see Open issues)
rerun: 91 passed in 254.74s (0:04:14)
$ uv run nox -s e2e
176 passed, 7 skipped in 2414.22s (0:40:14)      # Chromium + Firefox full path; 7 skips: clean_install's tests
$ uv run nox -s security
42 passed, 2 skipped, 5 deselected in 17.07s      # -m "not e2e" (skips: wheel scan without a wheel; no sendmsg on Windows)
5 passed, 44 deselected in 113.85s (0:01:53)       # -m e2e
$ uv run nox -s clean_install
10 passed in 137.64s (0:02:17)
$ uv run nox -s statistical  # before the preview fix (pdf.py is not on its path)
43 passed in 425.38s (0:07:05)
$ uv run nox -s perf
19 passed in 364.29s (0:06:04)
$ uv run nox -s nightly       # before the final review fixes
1594 passed, 1 skipped, 10 deselected in 1230.75s (0:20:30)
$ uv run python scripts/check_traceability.py --release
traceability: 376 rows, 0 problems
```

## Post-M12 — undefined numbers in the JSON export (2026-12-07)

**Built.** The user's ruling on the M12 open issue: the JSON report now lists every number the HTML report prints, including undefined ones.
- A printed number that is None in the report data (shown "—", e.g. a slice's TPR with no true events) is written to `numbers` as `value: null, reason: "undefined"`. For an interval, each undefined end (`.0`, `.1`) is listed.
- Which keys are numbers comes from the HTML renderer, which now records every key it prints (`printed_numbers` in `ecw/report/html.py`). A None that is not a printed number (an empty label, a missing badge, a sentinel) is not listed.
- `schema_version` stays 1: the schema already allowed a null value with a reason (non-finite values), so the change only adds entries. Recorded in DECISIONS.

**Tests.**
- `tests/report/test_json_report.py`: written RED first.
  - `test_undefined_numbers_are_null_with_a_reason` (unit).
  - `test_every_printed_undefined_number_is_in_the_export` (D17; the expected keys come from parsing the rendered HTML).
  - `test_schema_and_numbers` now expects exactly the numeric leaves plus the printed undefined keys.
- `tests/report/test_numbers_match.py` and `tests/e2e/test_full_path.py`: every printed key must now be present in the JSON. An undefined one must be null with the reason "undefined"; before, an absent key was accepted.

**Verification output.**

```
$ uv run nox -s lint types
All checks passed!   types: successful (110 source files)
$ uv run nox -s fast          # under `timeout 900`
1593 passed, 2 skipped in 146.09s (0:02:26)
ecw.core coverage: line 97.2% (min 90%), branch 91.1% (min 80%)
$ uv run nox -s report
93 passed in 153.07s (0:02:33)
$ uv run pytest tests/e2e/test_full_path.py tests/e2e/test_report_screen.py -m e2e
4 passed in 67.32s (0:01:07)      # full D17 path in Chromium and Firefox, report screen
$ uv run nox -s security
42 passed, 2 skipped, 5 deselected in 4.32s
5 passed, 44 deselected in 68.38s (0:01:08)
$ uv run python scripts/check_traceability.py --release
traceability: 376 rows, 0 problems
```

## Public repository and independent review (2026-12-08)

**Built.**
- The repository is public at github.com/eyal-algocell/event-classifier-workbench under the MIT license.
- README rewritten for a first-time user, and `CONTRIBUTING.md` added. The README quick start was tested end to end on a fresh clone.

**Independent review** of everything since the M12 merge (the JSON-export change and the public-repo docs). A reviewer that did not write the code reported 7 findings:
1. **The old `v.prof` profiler dump is still in git history.** It contains local paths with the Windows username. It is no longer tracked, but removing it from history needs a rewrite of the public history. Left for the user's decision.
2. **The new undefined-number test took its expected keys from the same tags it was checking.** Fixed: the independent HTML parser in `test_numbers_match.py` now also fails on a bare "—" outside a tagged number. It went RED on all three scenarios with 5 untagged dashes each.
3. **The report printed undefined numbers as a literal "—" without tagging them,** so they were missing from the JSON. The report reviewer found one cell; the new check found eight: corrected AUC, pAUC, TPR at target FPR, a metric's interval, delta TPR, comparison p-value, error score and margin. Fixed: they print through the number tags (an interval that is None as a whole prints one "—" and is listed as `.0`/`.1` null). The comparison's own baseline row has no delta TPR by design; that cell is marked `na` (not applicable) and is not a number. The layout snapshot changed accordingly (reviewed: 5 cells, nothing else).
4. **`render_json` now always renders the HTML.** Measured: 0.04 s of the 0.79 s D17 export. No change.
5. **CONTRIBUTING overstated what CI runs on a pull request.** Fixed: statistical and perf run nightly.
6. **The README implied an offline wheel install without the dependencies.** Fixed: it now describes downloading a wheelhouse, and Chromium's one-time download.
7. **The `pyproject.toml` classifier lists Python 3.12 while CI tests 3.11.** Kept: every local verification run uses CPython 3.12.14, so both versions are exercised.

**Open issues.**
- The clean-install T5 walkthrough failed once: "Show me" was outside the viewport. It passed on the rerun.

**Verification output.**

```
$ uv run nox -s lint types
All checks passed!   Success: no issues found in 110 source files
$ uv run nox -s fast
1593 passed, 2 skipped in 180.84s (0:03:00)
ecw.core coverage: line 97.2% (min 90%), branch 91.1% (min 80%)
$ uv run nox -s report
93 passed in 157.45s (0:02:37)
$ uv run pytest tests/e2e/test_full_path.py tests/e2e/test_report_screen.py -m e2e
4 passed in 61.12s (0:01:01)
$ uv run nox -s security        # docs change, before the review fixes
42 passed, 2 skipped, 5 deselected; 5 passed, 44 deselected
$ uv run nox -s clean_install   # docs change, before the review fixes
first run: 1 failed (T5 "Show me" outside the viewport), 9 passed; rerun: 10 passed
```

## Agent client and agent skills (2026-12-08, post-v1, user request)

ECW can now be driven from code by people and AI coding agents, without the web app.
- `ecw/agent.py`: `Client` (in-process server on a free 127.0.0.1 port, or attach to `ecw serve`; refuses any non-loopback URL), background tasks waited for, `revision: "auto"`, `upload`, `download_report`. `ecw api METHOD PATH` on the command line keeps the session between calls (`<ECW_HOME>/agent.json`). Tests: `tests/api/test_agent_client.py`.
- A probe of every route through the client found a pre-existing 500: the report crashed for tree and rule models (`m.formula` under StrictUndefined). Fixed in `sections.html.j2`, test first (`test_report_renders_with_non_linear_models`).
- Skills: `.claude/skills/ecw-analysis` (workflow from code, methodology guardrails, API reference recorded from real calls) and `ecw-develop` (testing rules, commands, extending). Mirrored to `.agent/skills` for Antigravity by `scripts/sync_skills.py`; `tests/unit/test_skills_mirror.py` fails if the trees differ.
- Skill evaluation (skill-creator, 3 cases, with and without the skill): 13/13 assertions pass in both configurations; the skill cut tool calls and tokens (full path: 16 vs 23 calls, 101k vs 123k tokens). The with-skill run found that `download_report("html")` failed on text answers: fixed, test first. Both runs needed a committed single-feature operating point before the report; the skill now says so.

Verification:
```
lint/types: success
fast: 1601 passed, 2 skipped (no sendmsg on Windows; no built wheel) — ecw.core coverage line 97.2%, branch 91.1%
report: 94 passed
security: first run 1 failed, 4 passed (e2e part; failure not captured); two reruns: 42 passed, 2 skipped / 5 passed — recorded as intermittent, alongside the open Windows hang
tests/api/test_agent_client.py + tests/unit/test_skills_mirror.py: 8 passed
```

Independent review of the agent client (5 findings, all fixed test first):
1. High: `urllib`'s default opener sent requests through a configured HTTP proxy (environment or Windows registry), so data could leave the machine. The client now uses an opener with no proxy; `test_the_client_never_uses_a_proxy` traps a proxy and asserts it sees nothing.
2. `ecw api POST /api/dataset/sheet` did not reopen the session (prefix match): sessions are now matched exactly; workbook test added.
3. `--no-wait` without `--url` returned an unusable task id: refused with `no_wait_needs_url`; the CLI prints the real HTTP status.
4. Bad arguments printed a traceback: now a JSON error (`bad_request`, status 0).
5. A failed server start leaked the socket: closed before raising.
The reviewer also saw test-order pollution when all of `tests/security` runs in one process (`asyncio.run() cannot be called from a running event loop`), unrelated to this change; likely the intermittent security failure above.

```
tests/api/test_agent_client.py + tests/unit/test_skills_mirror.py: 15 passed
fast: 1607 passed, 2 skipped, 1 failed (no-remote-URL scan caught a "http://127.0.0.1:PORT" hint in an error message; reworded) ; security after the fix: 42 passed, 2 skipped
lint, types: success
```
