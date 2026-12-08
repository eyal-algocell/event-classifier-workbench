# ECW — Decisions

Decisions on ambiguous spec points are N01–N57 in [SPEC_NOTES.md](SPEC_NOTES.md); they were approved with the plan on 2026-11-20 and are not repeated here. This file records everything decided since: dependencies, implementation rulings and tolerance calibrations.

## Dependencies

Each dependency is pinned exactly in `pyproject.toml` / `frontend/package.json` and locked in `uv.lock` / `package-lock.json`. Add one only when a task needs it.

### Runtime (Python)

| Package | Version | Added in | Why |
| --- | --- | --- | --- |
| numpy | 2.4.6 | M0-T06 | Arrays and the PCG64 generator behind every seeded operation |
| scipy | 1.17.1 | M1-T02 | Closed-form ground truth (normal, Poisson); later DeLong/KS in the engine |
| pandas | 3.1.1 | M1-T01 | Tabular data and the C CSV parser for 200 MB / 1M-row files (N26) |
| openpyxl | 3.1.5 | M1-T12 | Write shipped XLSX copies; read .xlsx uploads (M2) |
| xlrd | 2.0.2 | M2-T02 | Read legacy .xls uploads (spec §4) |
| pyyaml | 6.0.3 | M3-T07 | Read `metrics.yaml` (moved from dev to runtime) |
| fastapi | 0.124.4 | M8-T01 | HTTP API (spec tech stack); docs/OpenAPI UIs disabled since they load CDN assets |
| uvicorn | 0.38.0 | M8-T01 | ASGI server bound to 127.0.0.1; proxy headers off |
| playwright | 1.63.0 | M10-T01 | Moved from dev: the default PDF renderer prints the report through Playwright's Chromium (N45). Users install the browser once with `python -m playwright install chromium`; without it the PDF export answers `pdf_unavailable` with that action |
| jinja2 (+ markupsafe 3.0.4) | 3.1.6 | M10-T01 | Report templates with autoescape on (spec §3: "Jinja2 HTML → PDF") |
| pypdf | 7.2.0 | M10-T01 | Reads the printed PDF's outline (page → section map) and stamps the running header and page numbers |

### Development (Python)

| Package | Version | Added in | Why |
| --- | --- | --- | --- |
| pytest | 9.2.0 | M0-T01 | Test runner (spec §14.1) |
| pyyaml | 6.0.3 | M0-T01 | Read workflow YAML in tests; later `metrics.yaml` and tutorials move it to runtime |
| ruff | 0.17.6 | M0-T02 | Lint and format |
| mypy | 2.4.1 | M0-T02 | Strict typing (spec §15) |
| types-pyyaml | 6.0.12.20261113 | M0-T02 | Type stubs for PyYAML |
| nox | 2026.10.20 | M0-T02 | One local command per CI level; CI calls only nox sessions |
| pre-commit | 4.7.0 | M0-T02 | Run ruff, mypy and the traceability check before each commit |
| hypothesis | 6.170.16 | M0-T03 | Property-based tests (spec §14.3) |
| pytest-cov | 7.1.0 | M0-T03 | Coverage data for the engine gate |
| httpx | 0.28.1 | M8-T01 | Transport for FastAPI's in-process TestClient (no sockets) |
| psutil | 7.1.3 | M8-T16 | Check the server's listening socket is bound to 127.0.0.1 only; RSS in perf tests |
| playwright | 1.63.0 | M9-T01 | E2E tests drive Chromium against a real `ecw serve`. Pinned to the release whose Chromium build (1243) is already installed on this machine. pytest-playwright was not used: its fixtures trip pytest 9 deprecations (warnings are errors); `tests/e2e/conftest.py` defines browser/page fixtures directly |
| pytest-xdist (+ execnet 2.1.2) | 3.8.0 | M6 | Runs the fast suite in parallel (`-n auto`): with coverage on Python 3.11 it had grown to 5:13, over the 5-minute budget. Every test uses explicit seeds, so results do not depend on worker order |
| pytest-benchmark (+ py-cpuinfo2 10.1.1) | 5.3.1 | M12-T01 | Engine budgets (spec §15, REQ-14.1-08): best-of-5 timings saved as JSON, compared with the previous nightly (a slowdown over 25% fails) |
| scikit-learn | 1.9.1 | M1-T13 | Independent reference for Monte Carlo truth checks; moves to runtime in M6 (models) |
| jsonschema | 4.26.0 | M1-T11 | Validate truth.json files against their schema |
| types-xlrd | pinned in pyproject | M2-T02 | Type information for xlrd |
| pandas-stubs, scipy-stubs, types-openpyxl | 3.1.0.261029, 1.17.1.5, 3.1.5.20261017 | M1 | Type information for mypy strict |

### Frontend (npm, exact versions, resolved with `--before=2026-11-06`)

| Package | Version | Why |
| --- | --- | --- |
| react, react-dom | 18.3.1 | UI framework named in spec §3 (React 18 per plan) |
| @fontsource-variable/inter | 5.3.0 | The one sans-serif family, bundled locally (spec §10.3); OFL licence |
| typescript | 6.0.3 | TypeScript strict (spec §15) |
| vite, @vitejs/plugin-react | 6.4.5, 4.7.0 | Local bundler; builds into `ecw/api/static` |
| vitest, @testing-library/react, @testing-library/jest-dom | 4.1.12, 16.3.3, 6.9.1 | Component tests |
| jsdom | 25.x | Test DOM. 27.x needs Node ≥ 20.19 (`require(esm)`); the machine has Node 20.11 |
| eslint, @eslint/js, typescript-eslint, eslint-plugin-react-hooks, globals | 10.14.0, 10.0.1, 8.72.1, 7.1.1, 17.14.0 | Lint |
| @types/react, @types/react-dom, @types/node | 18.x, 18.x, 20.x | Type declarations |
| d3-scale, d3-shape, d3-contour (+ @types) | 4.0.2, 3.2.0, 4.0.2 | Chart scales, line/area paths, density contours (spec tech stack); rendering is our own SVG |
| axe-core | 4.10.3 | Accessibility audit in E2E tests, injected from node_modules (no CDN) |

## Implementation rulings

| Task | Ruling | Cost if wrong |
| --- | --- | --- |
| M0-T03 | Engine coverage gate is on from M0 instead of from M3-T22; it is vacuous until the engine has code and then catches untested code from the first commit. | None |
| M0-T03 | `scripts/coverage_gate.py` checks line ≥ 90% and branch ≥ 80% separately, because coverage.py's `fail_under` merges them into one number. | One small script |
| M0-T05 | `OutboundBlocked` subclasses `ConnectionRefusedError`, so libraries that catch connection errors fail closed instead of crashing. | None |
| M0-T06 | Seed derivation mixes the key count into the entropy, so `("ab",)` and `("a", "b")` are different streams; negative seeds raise. | None |
| M0-T07 | Milestone slow tests run as `nox -s slow -- <paths>` instead of one `slow_m<N>` session per milestone. | Rename only |
| M0-T07 | A suite session whose test directory does not exist yet reports *skipped*, not *success*, so an empty level stays visible. | None |
| M0-T07 | GitHub Actions are pinned by major tag, not commit SHA, and cannot run until a remote exists (N53). Pin by SHA when the remote is set up. | Supply-chain exposure on CI only |
| M0-T09 | `npm audit` reports a moderate ReDoS in `minimatch` via typescript-eslint 8.72.1. It is lint-time tooling, never bundled or run on user data; the fix needs typescript-eslint 8.73.0, published after the 2026-11-06 cut-off. Upgrade at the next dependency refresh. | Developer-machine DoS on crafted globs only |
| M0-T09 | ESLint forbids the global `fetch` in the frontend; all requests go through one same-origin client (added in M9-T02). | None |
| M0-T09 | Static-asset checks skip when the frontend is not built and fail when `ECW_REQUIRE_STATIC=1`; the `frontend` nox session builds and then runs them with that flag. | None |
| M0 review | `OutboundBlocked` stays a `ConnectionRefusedError` subclass; the autouse blocked-attempt check makes a swallowed attempt fail the test, which was the reviewer's condition for keeping it. | None |
| M0 review | On Windows the guard wraps `asyncio.windows_events.IocpProactor.connect` and `.sendto`, a private asyncio API, because the Proactor raises no audit events. A Python upgrade that renames them is caught by `test_asyncio_tcp_to_ip_literal_is_blocked`. | Guard patch breaks on a CPython upgrade (test fails loudly) |
| M1-T01 | Datasets whose class mix comes from the model (D09, D10) register no prevalence and reject a prevalence argument. | None |
| M1-T01 | `ecw.synth` keys its own seed streams by (seed, dataset, purpose) instead of using `ecw.core.rng`, to keep the synth/core boundary. | None |
| M1 review | Generators reject unknown keyword arguments. The spec's "separation" argument is implemented for the single-signal sets D01, D03, D16; the multi-feature sets take no parameters. | Add parameters per dataset later |
| M1-T09 | D13 defect amounts the spec leaves open: 60 missing and 10 infinite cells per feature, 20 `N/A` in `f_d20`, constant column `calib_const`. Missing-label rows and duplicate sources carry no other defect, so every count is unambiguous. V10 counts copies beyond the first (`count_convention: extra_copies`). | Truth regenerates |
| M1-T10 | D17 design the spec leaves open: informative d′ 0.5/1/1.5/2/2.5, inverted `ttc_s` d′ = −1.2, redundant pair with d′ = 1.0 and 0.2 noise, suppressor as D07. The Bayes linear direction excludes the band feature and is normalized in raw units. | Truth regenerates |
| M1 review | D17/D18 missingness: 2% of rows miss one value each (98% of rows complete). A per-cell 2% rate would leave only 44% of rows complete for multi-feature models. | Regenerate D17/D18 |
| M1 review | D05 records both the population AP (0.26902) and the Monte Carlo expectation at n = 10,000 (0.27687, SE 0.00063, 5,000 scikit-learn replications); S17 uses the latter. | None |
| M1 review | Band features record `single_threshold_auc` (0.5) and `band_score_auc` (AUC of −\|x\|, 0.844) instead of an ambiguous `auc`. | None |
| M1-T12 | XLSX files are written with fixed zip timestamps and a reset `dcterms:modified`; reproducibility tests compare unzipped content, because deflate bytes differ between zlib builds. Shipped data: 8.4 MB. | None |
| M1-T13 | D17 Monte Carlo checks use n = 500,000 (40 columns at 2M rows is ~650 MB). | Weaker check on D17 only |
| M2-T01 | Decimal comma is converted when a ';'/tab column has comma-decimal cells and no point-decimal cells; a column mixing both is an error naming it (stricter than N23's 95% rule; it never guesses). | A few files need cleanup |
| M2-T01 | CSV blank lines are skipped, so CSV row IDs count records (header = 1). Excel row IDs are sheet row numbers (blank rows keep their numbers). | CSV IDs off by blank lines above a row |
| M2-T02 | .xlsx is read twice in openpyxl read-only mode (cached values, then formulas) to find formulas with no saved result; merged ranges come from the sheet XML. | 2x read time for large workbooks |
| M2-T04 | Missing tokens are exactly empty, `NaN` and `null` (case-insensitive, trimmed); `N/A` is a V8 non-numeric string, as D13's truth requires. | V5/V8 counts move between rules |
| M2-T05 | When two or more two-valued columns match the label-name rule, inference leaves the label unset; label values are compared case-folded. | One extra click |
| M2-T06 | A missing label or no features is a `mapping` error; a mapping naming columns absent from the file is a `mapping` error and stops further checks. | None |
| M2-T07 | V5 counts missing cells over all file rows; `impute_median` uses the median of labelled rows after global drops. | Counts differ only for unlabelled rows |
| M2-T08 | V7 needs a value on more than 5% of all rows at a column extreme, at least 3 distinct values, and a gap to its neighbour wider than the range of the other values (N20). It is a heuristic: a sentinel inside the data range is not flagged. | Missed sentinels need a manual choice |
| M2-T09 | Share thresholds (V7 5%, V9 99%) compare in integer arithmetic; V12 "> 0.95" ignores 1e-12 rounding noise. V10 compares features as numbers, NaN positions equal. | None |
| M2 review | Pairwise Pearson is exact on pairwise-complete rows via masked matrix products. Spearman ranks each column once and takes the masked Pearson of the ranks: exact without missing values, within 0.01 of exact pairwise at 5% missing in tests. Re-ranking per pair would take about an hour at 100k x 500. | A borderline V12 pair flips |
| M2 review | Profile histograms, KDE and box statistics are computed on values scaled to [-1, 1]; a KDE that is singular or not representable is omitted. | None |
| M3-T01 | Curves list points strictest-first for both directions; the lower form is the upper form of -x. | None |
| M3-T05 | `pr_curve` returns every operating point after (recall 0, precision 1), as scikit-learn 1.9 does. | None |
| M3-T06 | F1/Fβ use the count form; MCC is NaN when a confusion-matrix margin is zero (scikit-learn returns 0). | NaN vs 0 on degenerate points |
| M3-T07 | The spec's "F1 / Fβ" and "Log loss, Brier score" rows are two catalog keys each, sharing the spec texts (19 keys for 17 rows). | None |
| M3-T08 | A threshold prints as the shortest rounding within 5% of the gap between its neighbouring unique values; the operating-point sentence uses 1,000 false and 100 true events. | Display only |
| M3-T11 | `band_front` holds exactly the Pareto points (matches brute force); (0,0) and (1,1) may be dominated, so `BandFront.roc()` closes the curve for plotting and area. Equal points prefer the narrowest band, then the leftmost. | None |
| M3-T12 | Score ties within 1e-12 (relative) break by lower FPR, higher TPR, then the earlier (more conservative) point (N13). A criterion with no defined score anywhere (MCC on a constant feature) returns the trivial point with a message. | None |
| M3-T14 | Unmet constraint (N12): a false-alarm or precision target counts as met only by a point with TPR > 0; a catch-rate target only by a point with FPR < 1. When unmet, the trivial point is applied and the nearest achievable point is returned with a message, never applied. | None |
| M3-T20 | A feature with no values, or none for one class, gets a ranking row with a message and sorts last as excluded. pAUC uses the target FPR when one is set, else 0.1 (N17). | None |
| M3 review | A threshold equal to a data value (adjacent floats) prints its exact shortest repr; manual thresholds snap to the nearest grid threshold within the data range, and to "nothing / everything positive" beyond it. | None |
| M4 | R5's "published worked examples" need a pROC fixture not available offline. The DeLong reference is an independent O(n₊n₋) implementation from the 1988 definitions, plus a hand-worked case (N54). | An error shared by both implementations |
| M4-T05 | Bootstrap resamples are integer weight vectors over the once-sorted data; percentile CIs that miss the estimate are widened and flagged (N31). B = 200 is a prefix of B = 2,000 for the same seed. | None |
| M4-T06 | Fixed-threshold CIs without groups draw TP ~ Bin(P, TP/P) and FP ~ Bin(N, FP/N), the same law as the stratified bootstrap. | None |
| M4-T08 | Stability verdict "unstable" when the 95% threshold range exceeds 0.5 × the feature's standard deviation (N38). Independent check (`calibrate_tolerances --stability`, 200 replications): range/std for D02 has p95 = 0.286, for D16 p5 = 0.560, so 0.5 separates them. The range ends are actual resampled thresholds; infinite ones read as "never true" / "always true". | Verdict wording only |
| M4-T12 | S5 runs 200 replications instead of the plan's default 500, because each draws 100,000 fresh D17 rows; the pass criterion (≥ 95%) is unchanged. | Wider Monte Carlo error on S5 |
| M4 review | Grouped resamples that lose a class are skipped and counted (`n_failed`) in every bootstrap, never raised. Band-mode stability reuses one sorted index per feature (5.2 s → under 2 s at 10k rows, B = 200), and stability and the ROC band accept `cancel` and `progress`. Fixed-threshold CIs draw TP and FP from separate streams, so B = 200 is a prefix of B = 2,000. | None |
| M4-T09 | The ROC band interpolates TPR linearly at each grid FPR (top of a vertical segment), is widened to include the empirical curve, and is made monotone. | Band shape only |
| M4-T12 | An "accuracy trap" info note (spec §6.3 pitfall) appears when the minority class is below 10%, the PR-promotion threshold, for S17. | None |
| M5-T03 | The grouped split stratifies groups by majority class and gives each next group (seeded order) to the part furthest below its row target. With one very large group, part shares can be several points off target. | Part shares off target |
| M5-T08 | Test numbers exist only as `TestLock.evaluate`'s return value, logged with a name, time and split version. The log stores JSON-safe deep snapshots, so neither the caller nor later code can change what was logged. | None |
| M5-T09 | `SplitHistory.evaluate` logs against the active version. Confirming a split with no test evaluation on the active, latest version replaces it; otherwise a new version is appended. An active-version pointer (`activate`) lets undo move back without deleting anything (N27). | None |
| M5 review | Grouped k-fold needs at least k groups, stratifies groups by majority class, and refuses a fold with one class. Checks on an empty part report `error` / `not_applicable` rather than `pass`. | None |
| M6-T10 | Depth-2 trees are fitted by exhaustive search (user ruling on S12): every root split and, per side, the best second split or none, over at most 50 midpoint thresholds per feature (nearest the quantiles), minimizing total weighted Gini; ties go to the tree with fewer leaves. Greedy CART solved D10 (XOR) in 8% of replications; the search solves it in 200/200. Depths 1, 3 and 4 stay CART. Checked against a brute-force search on 15 seeded datasets. | Threshold grid capped at 50 per feature |
| M6 review | Fit results carry model warnings (`perfect_separation`, `not_converged`, `collinear_features`). C tuning uses the fit's `class_weight`, and with k-fold CV each fold's preprocessing is fitted on that fold's fit rows only. A log transform reads x + c ≤ 0 (including 0) as missing, in the app and the snippet alike. The two-feature view draws a line only when the score is linear in the two shown features; otherwise it returns contour segments (marching squares on a 64 × 64 grid, endpoints refined by bisection onto the threshold). An all-missing Train column imputes 0.0 in trees as in linear models; clipping such a column is refused. | Out-of-domain log values fire the missing indicator |
| M7-T01 | Error-table margin is signed so positive means the predicted-event side: score − t (upper threshold, linear model), t − score (lower threshold), distance to the nearest edge for bands (positive inside an inside-band). Rule lists have no score: margin NaN, empty near-miss tab. NaN margins sort last. Test-part rows require a Test-lock entry with the same configuration name, the same configuration contents and the same split version; part names are normalized (case, spaces) and unknown parts are refused. The CSV formula guard (leading = + - @ tab CR LF gets a ') covers header names as well as text cells. | Callers must pass the rows of the named part (enforced by the M8 API, which derives rows from the part) |
| M7-T02 | Contributions are w′·(term(u) − term(ref)) per term, in transformed units. ref holds present features at their Train mean (after imputation) and missing features at their imputed value, so imputed values and missing-indicator terms contribute 0; bars sum to score − score(ref). For a complete row ref is the Train mean and this is the plan's score − score(μ); for a row with a missing value, the plan's two requirements (imputed values contribute 0, sum to score − score(μ)) cannot both hold, and the first wins. | Missing-indicator effect is not shown as a bar |
| M7-T04 | Decile slices put x ≤ edge k in slice k, so equal values share a slice and coinciding deciles yield fewer slices. Rows with the feature missing are left out of the slices but count toward the overall TPR/FPR the flags compare against. Labels use three significant digits of the slice's actual min and max. | None |
| M8-T04 | `POST /api/dataset?name=…` takes the file as the raw request body, streamed in 1 MB chunks into `ECW_HOME/incoming/` and then moved into the session folder; the size limit is enforced while streaming (and from Content-Length up front). Multipart upload was not used because Starlette spools uploads over 1 MB into the system temp folder, outside ECW_HOME. A mapping update sends the full mapping (every column's role, label, positive value); unknown or missing columns are refused. | No python-multipart dependency |
| M8-T08 | A confirmed split is stored as its config (not its assignment): the log entry `{number, config, replaces}` is append-only, and the assignment is recomputed from config + dataset (deterministic seed) and cached. A confirm replaces the active version when nothing was evaluated on Test with it (`replaces` names it), as in `SplitHistory`; otherwise it adds a version. Undo moves `config.split.active_version` only. Without a confirmed split every screen uses all data and is marked in-sample. | None |
| M8 review | Once a split is confirmed, part `all` is Test-locked (423) and the ranking uses Train rows (medians from Train); Profile alone stays on all data. Every part-derived cache key includes the active split config and the seed (`analysis_key`), so a re-split, undo or seed change never serves stale rows. A logged test configuration carries a context (dataset fingerprint, split config, seed); Test-part error rows need an entry with the same configuration and context. Replaced split versions stay resolvable, so undo after a replacing confirm works. State changes and the result cache are guarded by a lock (sync routes run in a thread pool). Origin must equal the request's own host:port (same origin), and uploads must be `application/octet-stream`, which a cross-site page cannot send without a preflight. The sheet route answers only while a workbook is waiting for a sheet choice. | None |
| M10-T09 | The Report screen previews the report as PNG images of exactly the exported HTML, rendered by the same offline Chromium. The app's security headers (`frame-ancestors 'none'`, `X-Frame-Options: DENY`, `style-src 'self'`) forbid framing a document with inline styles, and changing them would change the security model, so they stay as they are. PDF and preview run as tasks; a finished PDF is fetched once by a random token from the session's `reports/` folder. | Preview is not interactive (the exported HTML is) |
| M10-T10 | Every number the HTML report prints goes through one helper that tags it with its path in the report data and its format; the test rebuilds that data from public API calls and formats it independently. The untagged-digit scan exempts headings, table headers, names and labels (`class="label"`), ids and versions, timestamps, engine messages, finding sentences and caveats (templated, tested in T03/T04), code, settings JSON and chart internals (tested in T05). | Sentence numbers are checked by their own tests, not by data-num-key |
| M10-T03 | **User ruling (2026-11-27):** report sentences format numbers by the UI rules (§10.3), so the spec's example "AUC 0.91 [0.89, 0.93]; the next best is 0.04 lower" prints as "AUC 0.910 [0.890, 0.930]; the next best is 0.0400 lower"; the example is read as illustrative. AUC and its CI use three significant digits in both modes (a score, not a rate, as on the screens). | Sentences show 3 significant digits |
| M10-T02 | Page 1 recommends the configuration last evaluated on Test (the user's choice to deploy); before any Test evaluation, a model whose Validation ΔTPR at the target FPR has a CI above 0, else the best single feature's committed threshold. The report reads every number from the same route functions and caches the screens use; B = 2,000 intervals share one cache with the Refine task. | Recommendation rule is a reading of §11.2 |
| M10-T11 | **User ruling (2026-11-27):** one Chromium per server process, started on first use and owned by one thread; each report prints in a fresh in-memory (incognito) context with the same offline guards, closed afterwards, so nothing of a report stays on disk. The browser's own temp folder is in ECW_HOME and is removed at server shutdown (`shutdown_renderers`, also at exit). This replaces M10-T01's per-render profile in the session folder: launching and closing Chromium took 10–20 s per report on the target machine (security software), so the PDF missed its 20 s budget (25.9 s); with reuse it takes 5.6 s. | The browser stays resident while the server runs |
| M10-T01 | Pages are mapped to sections through the PDF outline Chromium builds from the section headings (`outline=True`), not through hidden marker text, which would stay in the text layer and show up in copy and search. The header (section title) and footer (`Page k of n`) are a second, transparent page set printed by the same renderer and merged with pypdf, so they stay vector and selectable. The renderer runs offline: host resolver maps everything to NOTFOUND, background networking and component updates are off, the context is offline, and every non-`data:`/`about:` request is aborted and recorded. WeasyPrint is used only when `ECW_PDF_RENDERER=weasyprint` and installed. Verified on Windows only so far; Linux runs when CI exists. | A heading text that repeats a section title would map to the first match |
| M10 review | When the settings changed after the last Test evaluation (the logged configuration differs from what an evaluation would log now: rule or model, data, split, seed), page 1 keeps the logged Test numbers, shows the rule as evaluated (feature rules), and leads its caveats with `changed_since_test`. Test counts below the small-count rule add `small_counts_test`. | Report text |
| M10 review | A background report job fails with `session_changed` ("Export the report again") if the active session or its revision changed since the request; a finished PDF is deleted once downloaded, older ones in `reports/` are swept before a new one is written, and a superseded job writes nothing. | None |
| M10 review | A Chromium that dies or hangs after a good start is detected (`is_connected`, a 300 s call timeout) and replaced on the next report; the failure reaches the user as `pdf_unavailable` with "Export again". | None |
| M10 review | The exported HTML carries a CSP meta (`default-src 'none'`, only `data:` images and fonts, inline style and script): the file loads nothing even in a browser without ECW's guards. Class counts are a list in the report data (label values may contain "."). | Snapshot rewritten |
| Bands | **User ruling (2026-11-28):** a committed band is the feature's operating point everywhere. A threshold commit replaces the whole entry, so a stored band is always the newer choice: `feature_rule` (Test evaluation, errors, slices, explanations), `/api/uncertainty` (its "fixed" intervals; stability is that of the Youden band, as for a manual threshold), the report (operating point, page 1 rule, both edges on the histogram) and the report's JSON classifier (kind `band`, criterion `manual`) all use it. `GET /api/operating-point` returns the band or the threshold; `GET /api/threshold` still returns the threshold form. Switching the screen back to Threshold calls `POST /api/band/clear` (an undoable commit), and a feature with a committed band opens in the band form. Every result carries `point`, which names the operating point its numbers belong to, so the screen matches bootstrap intervals to the point, not to a threshold value. Replaces the open M10-review row. | Decided |
| M9-T01 | Theme colours live in `tokens.json`; `scripts/export-tokens.mjs` writes `tokens.css` for the app and the report before each build (a Vitest test checks it is current). Inline `<style>` is not used because the CSP has `style-src 'self'`. `GET /api/dataset` was added so the page can restore the active dataset after a reload. | None |
| M9-T22 | Loading and error states are exercised with test-only server flags (`POST /api/_test/flags`: delay, fail or corrupt by path prefix; corrupt answers 200 with an unexpected body to exercise the error boundary), which exist only when the server starts with `ECW_TEST_MODE=1`; responses are never mocked. | None |
| M9-T22 | The state matrix covers the six screens that exist in M9. The Report screen is built in M10-T09, whose tests include its empty state; its loading and error states join `test_states.py` there. With no session, a tab keeps its screen and shows that screen's empty state (what to load first) instead of jumping to Home. | Report states land one milestone later |
| M9-T20 | `ui_mode` is a viewer preference: saved in the session config but outside undo/redo and without a revision bump; a new session takes the current mode, an opened one brings its own. Profile and Single feature are done when finished with Next (kept per session in localStorage); Load, Split and Combine are done when their result exists. Warning acknowledgements go to the `acknowledged_warnings` log. | Step progress for Profile/Single is per browser |
| M9-T09 | When the minority class is below 10% (the PR-promotion threshold), the distribution panel shows each class as a share of its own events by default, so a 1% class stays visible; a toggle switches to raw counts. The band form is served by `POST /api/band` (edges snapped with `snap_band`); the distribution panel uses `POST /api/distribution`, which histograms the part in use (Train once a split exists), not all data. | None |
| M0 | `[tool.uv] link-mode = "copy"`: on this machine hardlinks between the uv cache and the repo fail and leave half-installed packages. | Slower installs |
| M12-T01 | Performance budgets are enforced on the runner classes the nightly uses: GitHub-hosted `ubuntu-latest` and `windows-latest` (4 vCPU, 16 GB) and the development laptop. The 25% regression check compares with the previous saved run on the same runner (the CI cache keys benchmarks by OS); the first run on a runner only records. | A slower runner class would need its own baseline; the absolute budgets still hold |
| M12-T04 | The determinism golden (`tests/golden/d17_analysis.json`, 403 numbers) was written on the Windows development machine, not on Linux as the plan says: no Linux machine is available here. The check is symmetric, so CI's Linux job of the unit suite tests the same 1e-9 cross-platform bound. Rates are compared within 1e-9 absolute, everything else within 1e-9 relative. Regenerate with `uv run python scripts/update_golden.py` only after a deliberate numeric change. | If Linux disagrees beyond 1e-9 the CI job fails, and the golden must not simply be rewritten: the difference has to be explained first |
| Post-M12 (user ruling, 2026-12-07) | The JSON report lists every number the HTML report prints, including undefined ones: a printed number that is None in the report data (shown "—", e.g. a slice's TPR with no true events) is written to `numbers` as `value: null, reason: "undefined"`; for an interval, each undefined end (`.0`, `.1`) is listed. Which keys are numbers is taken from the HTML renderer's tags, so a None that is not a printed number (an empty label, a missing badge, a sentinel) is not listed. `schema_version` stays 1: the schema already allowed `value: null` with a reason (non-finite values), so the change only adds entries. | A consumer that assumed every listed value is a number must already handle null (non-finite values) |
| Post-M12 (user request, 2026-12-08) | ECW can be driven from code by people and AI coding agents (Claude Code, Antigravity) without the web app: `ecw.agent.Client` and the `ecw api METHOD PATH` command call the same HTTP routes as the interface, so sessions, undo, the Test lock, warnings and reports behave identically. The client starts the server in its own process on a free 127.0.0.1 port, or attaches to a running `ecw serve`; it refuses any URL that is not `http://127.0.0.1` or `http://localhost`, so the security model is unchanged (no new listener address, no outbound request). Between `ecw api` calls the active session ID is remembered in `<ECW_HOME>/agent.json`. Agent skills live in `.claude/skills/` (source) and `.agent/skills/` (copy for Antigravity, kept identical by `scripts/sync_skills.py` and a test). | None for the web app; the API was already the only way in |

## Tolerance calibrations

Calibrated by `scripts/calibrate_tolerances.py` (M4-T12, N55): 500 replications on seeds 900,000+r, estimated with independent NumPy code (not ECW), frozen as the 99th percentile of the absolute error in the dataset's truth.json.

**Safety gate, stated plainly.** N55 asked for the frozen value to be at most 4× the *analytical* standard error. These estimators (a Youden threshold, band edges) have no closed-form SE, so that bound cannot be applied. The script's gate is a sanity check only: the 99th percentile must not exceed 4× the RMS error of the same sample, which catches heavy tails or a broken estimator. Measured against 4× the SD of |error| from the same sample (a stricter bound), all three frozen values would exceed it slightly: S4 0.185 vs 0.183, S7 edges 0.185 vs 0.165, S7 J 0.036 vs 0.031. The independent M4 review judged the freeze a faithful use of §14.4. In its words, tolerances "are derived from the estimator's standard error at the test's n". S4's estimator has a signed SD of about 0.080, so 0.185 is about 2.3 SE.

**Pass share.** The statistical tests use other seeds (950,000+r) and require at least 97% of replications within the frozen value. PLAN M4-T12 said 99%, but a 99th-percentile tolerance with a 99% share fails about half the runs. 97% is 4.5 binomial SD below the expected 99%. Known limitation: these checks have low power; an ECW bias under about 0.1 would pass.

| Test | Quantity | Spec provisional | Calibrated (frozen) | RMS error |
| --- | --- | --- | --- | --- |
| S4 | D02 Youden threshold vs d′/2 (f_d20, n = 5,000) | 0.15 | **0.185** | 0.079 |
| S7 | D04 band edges vs ±0.860 | 0.10 | **0.185** | 0.088 |
| S7 | D04 band J vs 0.582 | 0.03 | **0.036** | 0.013 |

All three calibrated values are larger than the spec's provisional ones. The spec marks those as initial values to be confirmed by this Monte Carlo run. The Youden objective is flat near its optimum, so the chosen threshold varies more at n = 5,000 than the provisional numbers assumed.

Models (M6-T23), estimated with scikit-learn logistic regression on a 60/40 split, frozen the same way:

| Test | Quantity | Spec provisional | Calibrated (frozen) |
| --- | --- | --- | --- |
| S8 | D06 validation AUC vs 0.890 | 0.015 | **0.0182** |
| S9 | D07 weight ratio w₂/w₁ vs −0.8 | 0.10 | **0.0475** |
| S9 | D07 validation AUC vs 0.881 | 0.015 | **0.0184** |

The AUC tolerances come out slightly larger than provisional, consistent with the standard error of a validation AUC on about 2,000 rows (≈ 0.007). The ratio tolerance comes out tighter than provisional.
