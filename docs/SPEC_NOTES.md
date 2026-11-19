# ECW — Spec notes (Stage 1)

Source: `docs/SPEC.md`, exported 2026-11-20 from the Claude Docs spec. Two embedded diagrams (§3 architecture, §10.2 analysis flow) did not survive the export; only their captions remain. Nothing in the text depends on them, but they are not in the repo.

## 1. Summary

ECW is a single-user web app that runs entirely on the engineer's machine: a Python server bound to 127.0.0.1 serves a React UI, and nothing ever leaves the box. The user loads a table of events (one binary label, ~40 numeric features, thousands of rows); the app validates it, profiles it, and for each feature computes ROC/PR curves and picks a threshold or band by a chosen criterion (Youden, target FPR, cost, …) while five linked views follow a draggable threshold. The data is split into Train/Validation/Test with visible representativeness checks, and Test is locked behind a logged, named "evaluate once" gate. Several features can be combined into simple, deployable forms (linear score, two-feature rule, shallow tree), compared against the best single feature with paired tests, and exported as JSON plus a Python snippet in original units. Every number carries a confidence interval and links to one metric catalog (`metrics.yaml`) that the UI, report and tests share. A templated HTML/PDF/JSON report puts the recommended rule, its held-out performance and its caveats on page 1. Synthetic datasets with analytically known answers drive both the test suite and a guided walkthrough for engineers new to ROC analysis; an expert mode exposes all controls over the same engine.

## 2. Ambiguities, contradictions and gaps

"Blocks" = blocks planning. None do; every item has a default that is recorded here and will be copied into `docs/DECISIONS.md` in M0. Items marked **⚑** change something a reader of the spec might not expect and are listed again at the approval gate.

### Scope (v1/v2) conflicts

| # | § | Issue | Proposed default | Blocks |
| --- | --- | --- | --- | --- |
| N01 | §16 vs §14.2–14.6 | Test plan references v2 items: R1 "D01–D18", R9 C snippet, S15 (D14), S16 (D15, metadata slices), E2E "T1–T9". | v1 runs R1 on D01–D13, D16–D18; R9 Python only; S15, S16, T7, T9 E2E deferred. All listed in the matrix as v2. | No |
| N02 | §16 vs §12 | Grouped split and grouped bootstrap are v1, but the only grouped dataset (D14) is v2. | Implement grouped split, grouped k-fold and group-resampling bootstrap in v1; test with Hypothesis-generated groups and a small ad-hoc fixture built in the test (not a shipped dataset). | No |
| N03 | §4 vs §16 | Time/order and Metadata roles are mappable (§4, v1) but time-ordered split and metadata slices are v2. | Roles are mappable and persisted in v1. Metadata columns appear in the error table (§9.3). Time-ordered/manual split modes exist in the mode enum and return "not available in this version". | No |
| N04 | §1 vs §8.1/§16 | §1 lists linear SVM among model families; §8.1 and §16 put it in v2. | v2. Model families are a registry so it can be added without touching callers. | No |
| N05 | §2, §6.3 vs §16 | "Calibration" (expert statistics) is not in the §16 table. Log loss and Brier are in the v1 catalog. | v1: log loss and Brier for probabilistic models. Reliability plot deferred to v2 ("deeper diagnostics"). | No |
| N06 | §8.5 vs §16 | §8.5 says a C snippet is generated; §16 defers it. Open question 3 (deployment target) is unanswered. | JSON is the canonical export; code generators are plugins registered against it. v1 ships JSON + Python. | No |
| N07 | §3 | Docker image is offered as packaging, but a server bound to 127.0.0.1 inside a container is unreachable from the host. Satisfying both needs a change to the security model. **⚑** | v1 ships the pip-installable wheel only. Docker deferred until you decide how the bind rule applies in a container. | No |
| N08 | §12.1 | Shipping D18 (100,000 × 40) as CSV + XLSX adds roughly 70 MB to the package. **⚑** | Ship pre-generated D01–D13, D16, D17. D18 ships its `truth.json` and is generated on demand (`ecw synth D18`), deterministic from the fixed seed. | No |

### Single-feature analysis

| # | § | Issue | Proposed default | Blocks |
| --- | --- | --- | --- | --- |
| N09 | §4 V11 vs §5.2 | PR curve promoted when minority < 5% (V11) or < 10% (§5.2). | Promote at < 10% (§5.2 owns the behavior); V11 info message fires at < 5%. Both are named constants. | No |
| N10 | §5.1 vs §5.2 | Band candidate edges are "the unique values"; thresholds elsewhere are midpoints between unique values. | Band edges are midpoints too (plus ±∞), so no tied value is ever split. Above 2,000 unique values, the midpoints nearest 200 quantiles. | No |
| N11 | §5.2 | Midpoint convention needs endpoints and an adjacent-float rule. | Grid is `[-inf, midpoints…, +inf]`. Midpoints computed as `a/2 + b/2` (no overflow, E8). If the midpoint equals `a` or `b` (adjacent floats), use `b` with `≥`. Sklearn's thresholds differ by convention; R2 compares the (FPR, TPR) arrays. | No |
| N12 | §5.3 vs P9, E13 | "Constraint cannot be met … show the nearest achievable point" vs P9 "in-sample FPR ≤ α always". The trivial rule "never positive" always has FPR = 0, so target FPR is never strictly infeasible. **⚑** | A constraint is *unmet* when only trivial points (TPR = 0, or FPR = 1 for target TPR) satisfy it. The result is then `feasible=False`, the applied threshold is the trivial one (P9 holds), and `nearest_achievable` is returned separately for the UI to offer — never applied silently. | No |
| N13 | §5.3 | Tie-breaking between equally good thresholds is unspecified; needed for determinism and P8. | Lexicographic: best criterion value → lower FPR → higher TPR → threshold closest to the conservative side (higher `t` for `x ≥ t`). | No |
| N14 | §5.3 | Rule search and band search rank candidates "by the active criterion", so each criterion must score an arbitrary (TP, FP, FN, TN) point, not just a ROC. | Each criterion is `(constraint, objective)` over a set of confusion points. One implementation serves ROC, band front and rule grids. `Manual` falls back to Youden for searches. | No |
| N15 | §5.4, P10 | A hand-dragged band need not lie on the Pareto front. | P10 applies to computed criteria; manual bands are exempt and labeled "manual". | No |
| N16 | §5.2, §5.3 | Cost at deployment prevalence π and CI for prevalence-adjusted precision are not defined. | Cost = c_FP·(1−π)·FPR + c_FN·π·FNR. Adjusted precision/NPV get a CI from independent binomial resampling of TPR and FPR. | No |
| N17 | §5.5, §8.4, §8.6 | "Target FPR" is used in the ranking table and comparison panel even when no target-FPR criterion is active. Open question 4. | Session setting `target_fpr`, unset by default. pAUC range and "TPR at target FPR" use it when set, else α = 0.1 (the §5.2 default), and the column header states the value. | No |
| N18 | §5.2 | AUC CI method at small n. | DeLong Wald interval clipped to [0, 1] (as pROC). If S2 fails on D16 (n = 60), that is evidence about the spec's coverage band, not a reason to loosen it — see risk R2 in the plan. | No |
| N19 | §5.1 | AUC confidence interval and rank for band forms: DeLong does not apply to a Pareto front. | Band-front area and band edges get bootstrap CIs; metrics at a fixed band get Wilson CIs. | No |

### Validation and ingestion

| # | § | Issue | Proposed default | Blocks |
| --- | --- | --- | --- | --- |
| N20 | §4 V7 | Sentinel rule ("single value > 5% of rows at the column's extreme") also fires on legitimate count features (D12: zero is ~14% of rows) and on constant columns. **⚑** | V7 additionally requires ≥ 3 unique values and a gap between the extreme value and its neighbor larger than the range of the remaining values. Skipped for columns already flagged V9. | No |
| N21 | §4 | Positive-value inference when neither label value is in the listed set. | Pick the value that sorts last, mark the mapping "please confirm", and require confirmation in both modes. | No |
| N22 | §4 | Several two-valued columns and none named like a label. | No pre-fill; the user must choose. | No |
| N23 | §4 | Encoding and decimal-comma detection method. | BOM → UTF-8 → cp1252. Decimal comma when the delimiter is `;` or tab and ≥ 95% of non-empty cells in a column match `-?\d+,\d+`. Otherwise a clear error naming the column. | No |
| N24 | §9.3 | "Original file row number" base. | The row number as seen in a spreadsheet or editor: header is row 1, first event is row 2. | No |
| N25 | §12.2 D13 | "Exact list of warnings V2–V10": V2 and V3 are errors and do not fire on D13. | Truth lists each of V2–V10 with `fires: true/false` and counts. The generator records what it injected (bookkeeping), so counts are independent of ECW. Duplicates are copied last, from clean rows. | No |
| N26 | stack | pandas is not in the §3 stack but 200 MB / 1M-row parsing needs a C parser; `.xlsx`/`.xls` need openpyxl / xlrd. | Add pandas, openpyxl, xlrd (pinned, recorded in DECISIONS). statsmodels is a test-only dependency (R6). | No |

### Splitting and the test lock

| # | § | Issue | Proposed default | Blocks |
| --- | --- | --- | --- | --- |
| N27 | §7.4 vs §10.4 | Undo/redo must not be able to erase a test evaluation. **⚑** | The test-evaluation log and split versions are append-only and live outside undo history. Undo moves the *active* split pointer; logged evaluations stay. The lock is enforced server-side: no endpoint returns Test-part metrics except the logged evaluate call. | No |
| N28 | §7.2 vs §7.4 | Class-conditional Test histograms and Train-vs-Test KS drift are shown before the lock is opened. | Follow the spec: descriptive feature distributions of Test are visible; anything involving a threshold or model on Test is locked. | No |
| N29 | §7.1, §8.4 | With k-fold CV, where is the model threshold chosen? | On pooled out-of-fold scores over Train ∪ Validation; final model refit on Train ∪ Validation. | No |
| N30 | P3 | "Row order does not change any result" cannot hold for seeded splits/bootstraps. | P3 covers deterministic analytics (ROC, PR, AUC, criteria, DeLong, Wilson, profile). Seeded operations are covered by P11. | No |
| N31 | P14 | A percentile CI is not guaranteed to contain the point estimate (biased statistics, tiny samples). **⚑** | Reported intervals are widened to include the estimate, with a `widened` flag surfaced in the UI. This is conservative and makes P14 true by construction. | No |

### Models and export

| # | § | Issue | Proposed default | Blocks |
| --- | --- | --- | --- | --- |
| N32 | R8, R9 | "Identical labels" between engine, formula and snippet can fail at scores within 1e-9 of the threshold if each uses a different arithmetic path. **⚑** | The original-unit deployable form is canonical. After fitting, every score ECW reports (validation threshold choice, evaluation, error table, export) is computed from it with the same left-to-right summation the snippet uses. R8 compares that to the scikit-learn pipeline. | No |
| N33 | §8.1 | scikit-learn trees store float32 thresholds; a float64 rule built from them can disagree with `tree.predict` near a split. | scikit-learn only fits. ECW evaluates the extracted rules in float64 and recomputes leaf statistics from its own evaluator. | No |
| N34 | §8.2, §8.5 | Interactions are built after standardization; the deployed formula is in raw units. | Expand z_i·z_j algebraically into x_i·x_j, x_i, x_j and constant terms. Covered by R8. | No |
| N35 | §8.4 | Missing values at deployment for rules. | Linear models: Train-median imputation is part of the exported definition. Rules and single thresholds: a comparison with a missing value is false. Both stated in the export. | No |
| N36 | §8.6 | "Best single feature (baseline)": chosen how? | Highest direction-corrected AUC on Train among single-threshold forms, evaluated on Validation. The user may pick another baseline. | No |
| N37 | §8.4 | Hyperparameter grids are unspecified. | Logistic C ∈ 13 log-spaced values 1e-3…1e3; tree depth 1–4 × min-leaf {1%, 2%, 5% of Train}. Guided: L2, C = 1; tree depth 2. | No |
| N38 | §9.2 | "Stable/Unstable" verdict has no rule. | Unstable when the 95% bootstrap range of the threshold exceeds 0.5 × Train std of the feature/score. Constant calibrated in M4 so D02 reads stable and D16 unstable in ≥ 95% of replications. | No |
| N39 | §9.3 | δ for "near misses" and the contribution definition. | δ = 0.25 Train-std of the score, adjustable. Contribution = w′_i·(x_i − μ_i), i.e. relative to the Train mean. | No |
| N40 | §9.4 | "CI entirely below the overall value" is wrong-way for FPR. | Flag TPR when the CI is entirely below overall; FPR when entirely above. | No |

### Architecture, UI and report

| # | § | Issue | Proposed default | Blocks |
| --- | --- | --- | --- | --- |
| N41 | §3 | The endpoint list is not enough for the UI (sessions, ranking, bootstrap, errors, slices, catalog, undo, tutorials). | Treat it as the minimum; add endpoints under `/api`. | No |
| N42 | §1 vs §15 | "No job queue" vs cancellable bootstrap and progress for rule search. | One in-process background task runner with progress and cancel; no external queue. | No |
| N43 | §3 | Chart library: "Plotly.js (or Vega-Lite)". Draggable snapping threshold lines, full keyboard operation and < 100 ms linked updates are awkward in both. **⚑** | Custom React SVG charts on d3-scale/d3-shape/d3-contour, bundled locally. Recorded as a deviation from the named libraries. | No |
| N44 | §10.4, §15 | Where metrics are computed during a slider drag. | Server is authoritative (cached curve → O(1) lookup per move). The client only moves geometry. No metric formula is duplicated in TypeScript. Number *formatting* exists in both languages and is pinned by one shared test-vector file. | No |
| N45 | §3, §11.1 | PDF renderer: WeasyPrint needs GTK/Pango on Windows (not pip-installable); Chromium cannot print running section headers. **⚑** | `PdfRenderer` interface. Default: Playwright Chromium with networking hard-blocked, then page numbers and section headers stamped with pypdf. WeasyPrint as an optional extra. | No |
| N46 | §11.1 | "Interactive charts" in a self-contained HTML that must also print as vector PDF. | Report charts are SVG written by `ecw.report.svg`, with a small inline script for tooltips. Same SVG in HTML and PDF. | No |
| N47 | §11.3 | Which number format (guided/expert) the report uses. | The mode active when the report is generated, recorded in the report settings. | No |
| N48 | §3 | "Copy or hash of the input file." Open question 5. | Copy by default (needed for reload). The session folder is self-contained and relocatable, so a shareable export can be added later. | No |
| N49 | §3 | Loopback enforcement detail. | Bind 127.0.0.1; reject non-loopback peers; validate `Host` and `Origin` (DNS-rebinding); CSP `default-src 'self'`. No `--host` option. | No |
| N50 | §14.1 | How to capture network traffic portably and without admin rights. | Python audit hook on `socket.connect`/`getaddrinfo` in the server process and the whole test suite; Playwright request log in the browser; one CI job runs E2E in a container with networking disabled. | No |
| N51 | §10.1 | Layout below 1,280 px. | 1,280 px is the minimum supported width; below it, one column, best effort. | No |
| N52 | §13.1 | Expected-state and checkpoint-answer checks need an expression format in YAML. | Declarative predicates (`path`, `equals` / `approx` / `in` / `exists`) over a read-only view of session state. No `eval`. | No |
| N53 | §14.1 | CI system; there is no git repository or remote yet. | `git init` in M0. GitHub Actions workflows are written and mirrored by local `nox` sessions; I can only verify the local sessions until a remote exists. | No |
| N54 | §14.2 R5 | "Vetted reference implementation and published worked examples" for DeLong — none available offline. **⚑** | Reference = an independent O(n²) implementation written from the 1988 paper's definitions, kept in the tests. Published examples need a fixture from pROC that I cannot produce here; listed as an open item for you. | No |
| N55 | §14.4 | Calibrating * tolerances by running ECW would make the tolerance depend on the code under test. | Calibration uses independent reference estimators (NumPy/scikit-learn code in the calibration script). The frozen tolerance is the 99th percentile of the absolute error, and must be ≤ 4 × the analytical SE or the run stops for review. | No |
| N56 | §14.4 S13 | Simultaneous band method unspecified. | Campbell (1994) fixed-width band from the two Kolmogorov critical values at joint 95%. | No |
| N57 | §15 | Cross-platform ≤ 1e-9 needs golden values, which are ECW output. | Allowed for this requirement only, because the requirement *is* cross-platform equality; goldens are never used as correctness evidence. | No |

### Open questions from §16 — design stance

| Question | Default | How it stays cheap to change |
| --- | --- | --- |
| Visual split meaning | As §7.2 | Split modes are a registry; the bar is one component |
| Group ID available? | Optional everywhere | Grouped paths activate only when a group column is mapped |
| Deployment target | JSON + Python | Exporter plugins over the canonical JSON; fixed-point rounding already an option |
| Standard FPR budget | None; Youden default | `target_fpr` is one session setting with one default constant |
| Shareable sessions | Report only | Session folder is self-contained and relocatable |
| Operating systems | Linux and Windows | CI matrix covers both |
