# Event Classifier Workbench — System Specification

Nov 20, 2026 · @Eyal Betzalel

## 1. Purpose, scope and decisions

The Event Classifier Workbench is a local web application that takes a table of labeled events (rows) and numeric features (columns) and finds the threshold, band, rule or feature combination that best separates true events from false ones. It explains every number it shows, and it produces a report and a deployable classifier definition.

**In scope:** file ingestion and validation, single-feature ROC/PR analysis with interactive thresholds, train/validation/test splitting, multi-feature models (linear and nonlinear), uncertainty estimates, error analysis, an explanation layer, an exported report, synthetic datasets and a guided walkthrough.

**Out of scope:** feature extraction from video, model training on raw signals, multi-class labels, and cloud deployment.

### Decisions taken

| Topic | Decision | Consequence for the design |
| --- | --- | --- |
| Data size | Thousands of rows, about 40 feature columns | All computation is interactive (< 1 s per update); no job queue needed |
| Confidentiality | Data must not leave the engineer's machine | Local-only app, no external network calls, no CDN assets (section 3) |
| Metadata columns | Not guaranteed; synthetic examples have none | Group/time columns are optional; grouped splits activate only when one is mapped |
| Label | Binary | Exactly two label values after mapping; anything else is a validation error |
| Operating-point criterion | Differs per task | All criteria in section 5 are available and the active one is chosen per analysis |
| Classifier forms | All relevant forms | Single threshold, band, linear score, rule set (AND/OR), shallow tree |
| Model families | Linear and nonlinear | Logistic regression, LDA, linear SVM, decision tree (depth 1–4), optional interaction terms |
| Users | Guided by default, expert mode as a toggle | Two UI densities over one engine (section 2) |
| Integration | Standalone | No dependencies on internal systems; import/export by file only |
| Release scope | v1/v2 split as proposed | Section 16 |

### Assumptions to confirm

- **Visual split (question 5).** Interpreted as: the user sees the dataset as a horizontal bar, drags two dividers to set train/validation/test proportions, and sees live class counts and feature distributions per part, so imbalanced or unrepresentative splits are visible before training. Manual assignment of row ranges or brushed points is available in expert mode. Details in section 7.
- **Positive class.** "True" means the event of interest (the detection is correct / the event happened). The user can swap this in the column-mapping step.
- **Single user per instance.** No accounts, no shared server state.

## 2. Users and modes

One engine, two UI densities, switched by a persistent **Expert mode** toggle in the top bar. Switching never discards state; it only shows or hides controls.

| Aspect | Guided mode (default) | Expert mode |
| --- | --- | --- |
| Target user | New engineer, or anyone not fluent in ROC analysis | Experienced algorithm engineer |
| Navigation | Linear stepper: Load → Profile → Single feature → Split → Combine → Report | Free navigation across all screens |
| Explanations | Inline "What does this mean?" panels expanded by default | Collapsed to ⓘ icons; hover for one-line definition |
| Threshold criteria | Three presets: balanced (Youden), target FPR, target TPR | All criteria in section 5, plus custom cost matrix |
| Splitting | Visual split bar, stratified random | Adds grouped, time-based, manual row-range/brush assignment, k-fold CV |
| Models | Logistic regression and depth-2 tree, sensible defaults | All model families, hyperparameters, regularization path, interaction terms |
| Statistics | Point estimates + CI band | Adds DeLong tests, bootstrap settings, partial AUC range, calibration |
| Warnings | Plain-language warnings block progression until acknowledged | Warnings shown as badges, non-blocking |

**Personas:**

- **New engineer (Guided):** wants to load a table, see which feature separates the classes, pick a threshold with a target false-alarm rate, and export the result without making a statistical mistake.
- **Senior algorithm engineer (Expert):** wants to compare 40 features quickly, build a 3-feature rule or linear score, verify it on a locked test set with confidence intervals, and hand off a JSON definition plus a report.

## 3. Architecture and deployment

The app runs entirely on the engineer's machine: a local Python server bound to 127.0.0.1 serves a browser UI, and no data, telemetry or asset request leaves the machine.

&#91;embedded content: architecture · 3 runtime components, 3 local stores\]

The engine is a plain Python package, so the same code runs behind the UI, in notebooks and in the test suite.

| Layer | Choice | Rationale |
| --- | --- | --- |
| Packaging | One installable package (`pip install` from internal index) or a Docker image; started with `ecw serve` | One command to run; opens the browser at `http://127.0.0.1:<port>` |
| Backend | Python 3.11+, FastAPI | Same language as the reference libraries used in tests |
| Numerics | NumPy, SciPy, scikit-learn, statsmodels (optional) | Mature, testable against known results |
| Analysis engine | Pure Python package `ecw.core`, no web dependencies | Testable in isolation; reusable from notebooks and CI |
| Frontend | React + TypeScript, Plotly.js (or Vega-Lite) bundled locally | Interactive linked charts; all JS/CSS/fonts shipped in the package, no CDN |
| Report rendering | HTML (Jinja2 templates) → PDF via a bundled headless renderer (WeasyPrint or Playwright Chromium) | Same report in both formats, offline |
| Session storage | Local folder `~/.ecw/sessions/<id>/` holding the session JSON and a copy or hash of the input file | Reproducible reload; nothing stored server-side elsewhere |

**Security requirements:**

- Server binds to 127.0.0.1 only; refuses non-loopback connections.
- Content-Security-Policy forbids external origins; a CI test asserts zero outbound requests during an end-to-end run.
- Uploaded files are processed in memory or in the session folder; no temp files outside it.
- No telemetry, no update checks.

**Engine API (internal):** the frontend calls JSON endpoints, each a thin wrapper over `ecw.core`: `POST /dataset` (upload + validate), `GET /profile`, `POST /roc` (feature, split, direction mode), `POST /threshold` (criterion + parameters), `POST /split`, `POST /model/fit`, `POST /model/evaluate`, `POST /report`. All endpoints are deterministic given the session seed.

## 4. Data input, validation and profiling

The app accepts CSV (`.csv`, `.tsv`, auto-detected delimiter and encoding) and Excel (`.xlsx`, `.xls`; sheet picker if more than one) with one header row, one event per row, one binary label column and numeric feature columns.

### Column mapping

After upload the user confirms a mapping screen that the app pre-fills by inference:

| Role | Inference rule | Required |
| --- | --- | --- |
| Label | Column with exactly two distinct non-null values, named like `label`, `class`, `gt`, `is_*`, or the only such column | Yes, exactly one |
| Positive value | `true`, `1`, `yes`, `T`, `pos` (case-insensitive) mapped to positive | Yes; user can swap |
| Feature | Numeric column (≥ 95% parseable as float) | At least one |
| Group ID | Optional; user-assigned (e.g., clip or drive ID) | No |
| Time / order | Optional; datetime or monotonic integer | No |
| Metadata | Optional; categorical columns used for slicing (section 9) | No |
| Ignore | Anything else | — |

### Validation rules

Each rule produces an error (blocks analysis) or a warning (shown, acknowledged once).

| ID | Check | Severity | Default handling |
| --- | --- | --- | --- |
| V1 | File parses; header present; ≥ 2 columns | Error | — |
| V2 | Label has exactly 2 distinct values after trimming and case-folding | Error | List offending values and their counts |
| V3 | Each class has ≥ 10 rows | Error below 10, warning below 30 | — |
| V4 | Missing label | Warning | Rows dropped, count reported |
| V5 | Missing feature value (empty, NaN, `null`) | Warning | Per-feature policy: exclude row from that feature's analysis (default), impute median, or drop row globally |
| V6 | Infinite values | Warning | Treated as missing unless the user opts to clip to min/max |
| V7 | Sentinel values (a single value > 5% of rows at the column's extreme, e.g. −999) | Warning | User confirms whether to treat as missing |
| V8 | Non-numeric strings in a numeric column | Warning | Treated as missing; first 5 examples shown |
| V9 | Constant or near-constant feature (one value > 99% of rows) | Warning | Excluded from ranking, kept visible |
| V10 | Duplicate rows (all features + label identical) | Warning | Kept; count reported |
| V11 | Class imbalance (minority < 5%) | Info | PR curve promoted on the single-feature screen |
| V12 | Highly correlated features (\|Pearson\| or \|Spearman\| > 0.95) | Info | Pairs listed; collinearity warning in linear models |

### Profile screen

- Summary bar: rows, features, class counts and ratio, missing-value total.
- Per-feature table: min, max, mean, median, std, missing %, unique count, AUC (direction-corrected), KS statistic. Sortable; default sort by AUC.
- Per-feature panel: overlaid class-conditional histograms (shared bins) with an optional KDE line, and a box plot per class.
- Correlation heatmap of features (Spearman), clustered.
- All handling choices (V5–V8) are recorded in the session and printed in the report's data section.

## 5. Single-feature analysis

For any feature, the app computes the full ROC and PR curves, chooses a threshold by the active criterion, and lets the user move the threshold by hand while every linked view updates in under 100 ms.

### 5.1 Decision rule forms

| Form | Rule (positive if…) | Parameters | When to use |
| --- | --- | --- | --- |
| Upper threshold | x ≥ t | t | Larger values indicate a true event |
| Lower threshold | x ≤ t | t | Smaller values indicate a true event |
| Band (inside) | a ≤ x ≤ b | a, b | True events sit in a middle range (e.g., road angle near 0°) |
| Band (outside) | x < a or x > b | a, b | True events sit at both extremes |

**Direction.** By default the app computes AUC for x ≥ t; if AUC < 0.5 it switches to x ≤ t and shows a "direction: lower is positive" badge. The user can lock a direction. Ranking always uses the direction-corrected AUC, max(AUC, 1 − AUC), and labels it as such.

**Band search.** Candidate edges are the unique values (or 200 quantiles when there are more than 2,000 unique values). Every (a, b) pair gives one (FPR, TPR) point; the band ROC is the upper Pareto front of these points. The band form has two parameters and overfits more easily than a single threshold; the UI states this, and band thresholds are always confirmed on validation data.

### 5.2 ROC and PR computation

- Thresholds are placed at midpoints between consecutive unique values, so tied values are never split. The rule is reported exactly, e.g. `distance_m ≥ 12.35`.
- Ties between classes at the same value produce a diagonal ROC segment, not a staircase (standard handling, matches scikit-learn `roc_curve` with `drop_intermediate=False`).
- AUC = trapezoidal area = Mann–Whitney U / (n₊ × n₋).
- Partial AUC over FPR ∈ \[0, α\] (default α = 0.1), reported raw and McClish-standardized.
- PR curve with average precision (step-wise, not interpolated). Promoted to the main view when the minority class is < 10%.
- Deployment prevalence: precision and NPV depend on how common true events are. The user may enter an expected deployment prevalence; precision and NPV are then recomputed from TPR and FPR, and shown alongside the in-data values.

### 5.3 Threshold criteria

The active criterion is picked per analysis from a dropdown; its parameters appear beside it.

| Criterion | Picks the threshold that… | Parameters | Typical use |
| --- | --- | --- | --- |
| Youden's J | maximizes TPR − FPR | — | Balanced default, equal weight to both errors |
| Closest to (0, 1) | minimizes √(FPR² + (1 − TPR)²) | — | Alternative balanced choice |
| Target FPR | maximizes TPR subject to FPR ≤ α | α | False-alarm budget (common in ADAS) |
| Target TPR | minimizes FPR subject to TPR ≥ β | β | Miss-rate budget |
| Target precision | maximizes TPR subject to precision ≥ p | p, optional prevalence | Alerts must be trustworthy |
| Max Fβ | maximizes Fβ | β (1 = F1) | Imbalanced data, one score |
| Min expected cost | minimizes c\_FP × FP + c\_FN × FN, at data or deployment prevalence | c\_FP, c\_FN, prevalence | Errors have known, unequal costs |
| Equal error rate | FPR = FNR (nearest point) | — | Comparisons with literature |
| Max MCC | maximizes Matthews correlation | — | Imbalanced data, symmetric score |
| Max balanced accuracy | maximizes (TPR + TNR) / 2 | — | Equivalent to Youden; shown for familiarity |
| Manual | the user's slider position | — | Exploration, fixed legacy threshold |

If a constraint cannot be met (e.g., no threshold reaches FPR ≤ 0.1%), the app says so and shows the nearest achievable point.

### 5.4 Interactive threshold view

One screen, five linked views driven by a single threshold state:

1. **Distribution panel:** class-conditional histograms (true and false, shared bins) with a draggable vertical threshold line (two lines for a band); shaded areas show TP, FP, FN, TN.
2. **ROC panel:** the curve, the chance diagonal, the current operating point, the bootstrap CI band (section 9), and the criterion-optimal point marked separately from the manual point.
3. **PR panel:** same operating point on the PR curve.
4. **Confusion matrix:** counts and row percentages, colored by correct/incorrect.
5. **Metric cards:** TPR, FPR, TNR, precision, NPV, F1, MCC, accuracy, each with its CI and an ⓘ explanation, plus a plain sentence: "At this threshold, out of 1,000 false events, 23 are flagged as true; out of 100 true events, 91 are caught."

The slider snaps to midpoints between unique values; arrow keys move one step, Shift+arrow ten steps. "Reset to criterion" returns to the computed optimum.

### 5.5 Feature ranking screen

A sortable table of all features: direction, AUC \[95% CI\], pAUC, KS, TPR at the target FPR, Youden J and best threshold, missing %, and a small histogram sparkline per class. Clicking a row opens the interactive threshold view for that feature. Expert mode adds pairwise DeLong p-values between the top-k features.

## 6. Metric catalog and explanations

Every metric shown anywhere in the app links to one catalog entry; the catalog is a single source of truth, stored as a structured file (`metrics.yaml`) that the UI, the report and the tests all read.

### 6.1 Explanation template

Each entry has six fields, shown in this order in the explanation panel:

1. **Name and aliases** (e.g., "TPR — also sensitivity, recall, hit rate").
2. **One-line meaning** in plain words, no symbols.
3. **Formula** in terms of TP, FP, TN, FN.
4. **Your data now:** the formula with the live counts substituted, and a sentence in event terms ("91 of 100 true events are caught").
5. **When it matters:** the decision this metric informs.
6. **Pitfall:** the most common misreading.

### 6.2 Confusion-matrix vocabulary

TP = true event, classified true. FP = false event, classified true (false alarm). TN = false event, classified false. FN = true event, classified false (miss). P = TP + FN, N = FP + TN.

### 6.3 Catalog (v1)

| Metric | Formula | Plain meaning | Pitfall |
| --- | --- | --- | --- |
| TPR (sensitivity, recall) | TP / P | Share of true events the rule catches | High TPR alone says nothing about false alarms |
| FNR (miss rate) | FN / P = 1 − TPR | Share of true events missed | — |
| TNR (specificity) | TN / N | Share of false events correctly rejected | 99% sounds good but means 10 false alarms per 1,000 false events |
| FPR (false-alarm rate) | FP / N = 1 − TNR | Share of false events wrongly flagged | Not the same as "share of alarms that are wrong" (that is 1 − precision) |
| Precision (PPV) | TP / (TP + FP) | When the rule says true, how often it is right | Depends on prevalence; changes if the true/false mix changes |
| NPV | TN / (TN + FN) | When the rule says false, how often it is right | Depends on prevalence |
| Accuracy | (TP + TN) / (P + N) | Share of all events classified correctly | Misleading with imbalance: 99% by always saying "false" when 1% are true |
| Balanced accuracy | (TPR + TNR) / 2 | Accuracy with both classes weighted equally | — |
| F1 / Fβ | (1 + β²)·P·R / (β²·P + R) | One number combining precision and recall; β > 1 favors recall | Ignores TN entirely |
| MCC | (TP·TN − FP·FN) / √((TP+FP)(TP+FN)(TN+FP)(TN+FN)) | Correlation between rule and truth, −1 to 1 | Hard to interpret in event counts |
| Youden's J | TPR − FPR | How far the point is above the chance line | Assumes both errors cost the same |
| ROC AUC | Area under TPR vs FPR | Probability that a random true event scores higher than a random false event | Includes FPR regions you would never operate in |
| Partial AUC | Area under ROC for FPR ≤ α | Quality in the low-false-alarm region only | Raw values are small; use the standardized form to compare |
| Average precision | Σ (Rₙ − Rₙ₋₁)·Pₙ | Area under the PR curve | Baseline equals prevalence, not 0.5 |
| KS statistic | max over t of \|F₊(t) − F₋(t)\| | Largest gap between the two classes' cumulative distributions | One point, ignores the rest of the curve |
| Prevalence | P / (P + N) | Share of true events in the data | Data prevalence may differ from deployment |
| Log loss, Brier score | standard definitions | How good the model's probabilities are (models only) | Only meaningful for probabilistic models |

### 6.4 Contextual warnings

Shown next to the affected number, worded in plain language:

- Fewer than 30 positives or negatives in the evaluated set: "These numbers are uncertain; the 95% range for TPR is 0.74–0.97."
- CI width of AUC > 0.1.
- Threshold chosen and evaluated on the same data: "In-sample result; expect lower performance on new data."
- Test set evaluated more than once (section 7).
- Prevalence differs from the user's stated deployment prevalence by more than a factor of 2: precision shown for both.

## 7. Data splitting

Every threshold or model is fitted on Train, tuned on Validation, and reported once on Test; the split screen makes the partition visible and checks that each part is representative before anything is fitted.

### 7.1 Split modes

| Mode | How rows are assigned | Available in |
| --- | --- | --- |
| Stratified random (default) | Random, preserving the true/false ratio in every part | Guided, Expert |
| Random | Random, no stratification | Expert |
| Grouped | All rows sharing a group ID go to the same part; stratified at group level where possible | Expert; requires a mapped group column |
| Time-ordered | Earliest rows → Train, then Validation, then Test | Expert; requires a time/order column |
| Manual | User assigns row ranges, or brushes points on a scatter/histogram, to a part | Expert |
| k-fold CV | k stratified (or grouped) folds on Train ∪ Validation; Test held out | Expert |

All random modes use the session seed; the seed is shown and editable.

### 7.2 Visual split bar

- A full-width bar represents all rows. Two draggable dividers set the Train / Validation / Test proportions (default 60 / 20 / 20, snapping to 5%). Typing exact percentages is also allowed.
- Inside each segment: row count, true/false counts as a mini stacked bar, and prevalence.
- Below the bar, for the selected feature, three overlaid class-conditional histograms (one per part) show whether the parts look alike.
- In manual mode the bar becomes a row-index strip colored by assignment; the user drags ranges or uses a brush on any chart to assign.

### 7.3 Representativeness checks

Run on every split change, shown as a checklist with pass/warn icons:

| Check | Warn when |
| --- | --- |
| Minimum class counts | Any part has < 30 positives or < 30 negatives (error if < 5) |
| Prevalence drift | A part's prevalence differs from the overall by > 30% relative |
| Feature distribution drift | Two-sample KS test between Train and Test, per feature, p < 0.01 after Holm correction |
| Group leakage | A group ID appears in more than one part (only if a group column is mapped) |
| Exact duplicates across parts | Identical feature vectors in Train and Test |

### 7.4 Test-set lock

- Test results are hidden until the user presses **Evaluate on test** for a specific, named configuration (threshold or model).
- Each evaluation is logged with timestamp and configuration. After the first, the button shows the count and a warning: "Repeated test evaluations bias the result. Use validation to compare options."
- The report lists every test evaluation, not just the last.
- Changing the split after a test evaluation starts a new split version; earlier results stay attached to the old version.

### 7.5 Which data each screen uses

| Screen | Data shown by default |
| --- | --- |
| Profile | All rows (labeled "all data, descriptive only") |
| Single feature, before a split exists | All rows, with an "in-sample" warning on thresholds |
| Single feature, after split | Threshold chosen on Train; metrics shown for Train and Validation side by side |
| Models | Fit on Train, hyperparameters chosen on Validation (or CV), Test on request |

## 8. Multi-feature models

The Combine screen learns a classifier from several features, applies a threshold to its score with the same criteria as section 5, and shows whether it beats the best single feature on validation data by a statistically real margin.

### 8.1 Model families

| Family | Output form (what gets deployed) | Key settings | Release |
| --- | --- | --- | --- |
| Logistic regression | score = w·x + b; positive if score ≥ t | L2 / L1 / elastic net, C, class weights | v1 |
| LDA | score = w·x + b | Shrinkage (auto Ledoit–Wolf or fixed) | v1 |
| Two-feature rule search | (xᵢ op tᵢ) AND/OR (xⱼ op tⱼ) | Feature pair (or all pairs), quantile grid size | v1 |
| Decision tree | Nested if-then rules, exported as AND/OR rule list | Depth 1–4, min leaf size, class weights | v1 |
| Logistic regression with interactions | score = w·x + Σ vᵢⱼ xᵢxⱼ (+ squares) + b | Degree 2, selected pairs, L1 | v1 |
| Linear SVM | score = w·x + b | C, class weights | v2 |
| Direct operating-point optimizer | score = w·x + b, weights tuned to maximize TPR at FPR ≤ α | α, smoothing, restarts (initialized from logistic regression) | v2 |
| Gradient-boosted trees (reference only) | Not exportable as a formula; shown as a "ceiling" | Depth, trees, learning rate | v2 |

The boosted-tree reference answers "how much is a simple form leaving on the table?" If the ceiling is no better than logistic regression, there is no reason to deploy anything more complex.

### 8.2 Preprocessing

- Standardization (z-score) with mean and std computed on Train only; applied to Validation and Test.
- Missing values: median imputation from Train, plus an optional missing-indicator column per feature (expert).
- Optional per-feature transforms (expert): log(x + c), signed square root, clipping at Train percentiles.
- Interaction and square terms are generated after standardization.

### 8.3 Feature selection

- Manual: checkboxes on the feature list, pre-sorted by single-feature AUC.
- L1 path: the user drags a slider along the regularization path and sees which features enter; validation AUC/pAUC is plotted against the number of non-zero features.
- Forward stepwise (expert): adds the feature that most improves validation pAUC (or the active criterion), stops when the gain is < 0.005 or at a user-set maximum.
- A "max features" constraint applies to all methods (default 5).

### 8.4 Training and tuning

- Hyperparameters chosen by validation score (default metric: pAUC at the target FPR if one is set, else AUC), or by k-fold CV when enabled.
- The model's threshold is chosen on Validation scores by the active criterion, then frozen.
- Rule search evaluates every (feature pair, direction pair, AND/OR) combination on a 50-quantile grid per feature on Train; the top 20 by the active criterion are re-scored on Validation and listed.

### 8.5 Deployable form

- **Coefficients in original units.** The standardized model is converted to w′ = w / σ and b′ = b − Σ wᵢμᵢ/σᵢ, so the deployed formula uses raw feature values.
- **Coefficient rounding** (expert): round to k significant digits (default 3) or to a fixed-point grid; the app re-evaluates the rounded model and shows the metric change.
- **Rule display:** trees and rule searches are shown as readable rules, e.g. `IF distance_m < 18.2 AND road_angle_deg > 2.1 THEN true`.
- **Export:** JSON with feature names, transforms, coefficients or rules, threshold, criterion, split version, seed, data hash and validation metrics. A Python and a C snippet that evaluate the rule are generated from the same JSON.

### 8.6 Comparison with the best single feature

A comparison panel on the Combine screen, always on Validation (and on Test after an explicit evaluation):

| Row | AUC \[95% CI\] | pAUC | TPR at target FPR | Δ vs baseline | Paired p-value |
| --- | --- | --- | --- | --- | --- |
| Best single feature (baseline) | … | … | … | — | — |
| Each fitted model | … | … | … | … | DeLong (AUC), bootstrap (pAUC, TPR) |

Overlaid ROC curves of baseline and models; a plain-language verdict line such as "The 3-feature model catches 6 more true events per 100 at the same false-alarm rate (95% CI: 2 to 10)."

### 8.7 Two-feature view

For any two features: a scatter plot colored by class, with the learned decision boundary drawn (line for linear, step regions for rules and trees). In expert mode the user can drag the line's endpoints or the rule thresholds to define a manual boundary, which is then evaluated like any model. Above \~5,000 points the scatter switches to a density-contour view per class.

## 9. Uncertainty and error analysis

Every reported metric carries a 95% confidence interval, and every chosen operating point comes with the list of events it gets wrong, so the user can judge both how stable a result is and why it fails.

### 9.1 Confidence intervals

| Quantity | Method | Notes |
| --- | --- | --- |
| AUC (single model) | DeLong variance | Fast, exact for the empirical AUC |
| ΔAUC between two scores on the same events | Paired DeLong test | Used for feature-vs-feature and model-vs-baseline |
| TPR, FPR, precision at a fixed threshold | Wilson score interval | Fast enough for live slider updates |
| pAUC, TPR at target FPR, F1, MCC | Stratified bootstrap, percentile CI | B = 200 while interacting, B = 2,000 when "Refine" is pressed and for the report |
| Chosen threshold value | Bootstrap: re-run the criterion on each resample | Shown as a histogram of thresholds; wide spread = unstable threshold |
| ROC curve band | Bootstrap, vertical averaging on a 101-point FPR grid | Shaded band around the curve |

When a group column is mapped, bootstraps resample groups, not rows. All resampling uses the session seed.

### 9.2 Threshold stability panel

Shown under the interactive threshold view: the bootstrap distribution of the criterion-optimal threshold, its 95% range, and the TPR/FPR ranges that result. A verdict line: "Stable: 95% of resamples choose a threshold between 12.1 and 12.6" or "Unstable: thresholds range from 8 to 19; collect more data or use a coarser criterion."

### 9.3 Error table

At the current operating point, on the selected split part:

- Rows: all FP and FN events (tabs: FP, FN, near misses within ±δ of the threshold, all).
- Columns: row ID (original file row number), label, prediction, score, margin (distance from threshold in score units and in Train-std units), all features, metadata.
- Sorted by absolute margin, largest first (confident errors are the most informative).
- For linear models, a per-event contribution bar: wᵢ × xᵢ per feature, showing which features pushed the event across the threshold.
- Export to CSV with the original row IDs so events can be looked up in the source system.

### 9.4 Slice analysis

- **By metadata column** (when mapped): per category, n, prevalence, TPR, FPR with Wilson CIs; slices whose CI lies entirely below the overall value are flagged.
- **By feature quantile** (always available): performance per decile of a chosen feature, e.g. "the rule misses most true events when distance > 40 m". This works on the synthetic sets, which have no metadata.
- Slices with fewer than 20 events in either class are greyed out and not flagged.

## 10. UI/UX specification

The interface follows the analysis order (load, profile, explore single features, split, combine, report), keeps every chart linked to one shared state, and puts explanations one click away from every number.

### 10.1 Layout

- **Top bar:** dataset name and row count, split version and seed, Expert mode toggle, Undo/Redo, Save session, Generate report.
- **Left rail:** the six steps with completion state (empty, done, warning); free navigation in expert mode, linear in guided mode.
- **Main canvas:** the active screen; charts in a grid that reflows from 3 columns (≥ 1,600 px) to 2 (≥ 1,280 px).
- **Right drawer:** explanation panel (section 6) and warnings; opens when the user clicks any ⓘ or warning badge; pinned open by default in guided mode.
- **Bottom status strip:** current operating point summary (feature or model, rule, TPR, FPR, data part), always visible once a threshold exists.

### 10.2 Screens

| # | Screen | Main content | Primary action |
| --- | --- | --- | --- |
| 0 | Home | Recent sessions, "Load file", "Try a synthetic dataset", "Start walkthrough" | Load file |
| 1 | Load and map | Drop zone, file preview (first 50 rows), column-role mapping, validation results | Confirm mapping |
| 2 | Profile | Summary bar, feature table, class histograms, correlation heatmap | Pick a feature |
| 3 | Single feature | Ranking table + interactive threshold view (section 5.4) + stability panel | Set operating point |
| 4 | Split | Split bar, per-part distributions, representativeness checklist | Confirm split |
| 5 | Combine | Feature selector, model list, comparison panel, two-feature view, error table | Evaluate on test |
| 6 | Report | Report preview, section toggles, export buttons | Export HTML / PDF / JSON |

&#91;embedded content: analysis flow · 6 screens, 1 test gate\]

Guided mode walks this order; expert mode allows any order, but the test gate and its log apply in both.

### 10.3 Visual rules

- **Class colors:** one colorblind-safe pair used everywhere (e.g., blue for true events, orange for false); correct vs incorrect predictions additionally use filled vs hollow markers, never color alone.
- **ROC/PR charts:** square plot area, both axes 0–1, chance line dashed grey, operating point as a large marker with a crosshair to both axes.
- **Numbers:** rates as percentages with one decimal (91.3%) in guided mode, as decimals with three significant digits in expert mode; CIs in brackets \[88.1, 94.0\]; thousands separators on counts; thresholds printed with enough digits to separate adjacent unique values.
- **Typography:** one sans-serif family, bundled locally; tabular (monospace) figures in tables so columns align.
- **Density:** guided mode uses larger charts and fewer columns; expert mode shows compact tables and smaller multiples.
- **Themes:** light (default) and dark, both WCAG 2.1 AA contrast.

### 10.4 Interaction rules

- One shared state per session: changing the threshold, feature, split part or model updates every view; no view keeps a stale value.
- Updates under 100 ms for slider moves on 10,000 rows; anything slower shows an inline progress indicator, never a blocking modal.
- Every chart: hover tooltip with exact values, export as PNG/SVG, "copy data as CSV".
- Undo/redo covers mapping, handling choices, split changes and threshold changes.
- Empty, loading and error states are designed for every screen; errors say what happened and what to do next.
- Full keyboard operation for sliders, tables and navigation; visible focus states.

## 11. Report specification

The report answers three questions on its first page: which rule is recommended, how well it performs on held-out data (with uncertainty), and what the caveats are. Everything after page 1 is supporting evidence that a reviewer can check.

### 11.1 Formats

- **HTML:** one self-contained file (all images, fonts and scripts inlined), opens offline, interactive charts with tooltips.
- **PDF:** A4, rendered from the same HTML with static vector charts; page numbers and section headers on every page.
- **JSON:** the deployable classifier definition (section 8.5) plus all reported numbers, for downstream tooling.

### 11.2 Structure

| # | Section | Contents | Length |
| --- | --- | --- | --- |
| 1 | Summary | Verdict sentence; recommended rule in a highlighted box; headline metrics on Test with 95% CIs; up to 3 caveats; dataset, date, author | 1 page |
| 2 | Data | File name and SHA-256, rows, class counts, mapped columns, handling choices (V5–V8) and their row counts, validation warnings | ½ page |
| 3 | Split | Mode, proportions, seed, per-part counts and prevalence, representativeness checklist | ½ page |
| 4 | Feature screening | Top 10 features table (direction, AUC \[CI\], pAUC, TPR at target FPR); ROC overlay of the top 3 | 1 page |
| 5 | Operating point | Criterion and parameters; class histograms with the threshold; ROC and PR with the point; confusion matrix; metric table with CIs; threshold stability | 1–2 pages |
| 6 | Combined models | Only if fitted: comparison table vs baseline with paired tests; ROC overlay; formula in original units or rule text; coefficient table | 1–2 pages |
| 7 | Errors | FP/FN counts; 10 most confident errors; slice table (flagged slices first) | 1 page |
| 8 | Test evaluation log | Every test evaluation: time, configuration, result | ¼ page |
| 9 | Glossary | Only the metrics used in this report, from the catalog (section 6) | 1 page |
| 10 | Reproducibility | App version, library versions, seed, full settings JSON, data hash | ½ page |

### 11.3 Writing and figure rules

- Each section opens with one generated sentence stating its finding, e.g. "Feature `ttc_s` separates the classes best (AUC 0.91 \[0.89, 0.93\]); the next best is 0.04 lower."
- Generated sentences come from templates with tested wording; no free-form text generation.
- Every figure has a title that states the finding, labeled axes with units, a legend only when there is more than one series, and a one-line caption naming the data part (Train, Validation or Test).
- Numbers follow the UI formatting rules (section 10.3); every metric is in the glossary.
- Caveats are generated automatically from the warnings raised in the session (small counts, in-sample results, repeated test evaluation, prevalence mismatch, unstable threshold, flagged slices) and are never suppressed.
- The user may add a free-text note per section; notes are visibly marked as author notes.
- Section toggles let the user drop sections 4, 6, 7 and 9; sections 1–3, 5, 8 and 10 are always included.
- Target length: 6–10 PDF pages for a typical analysis.

## 12. Synthetic dataset catalog

Eighteen datasets, each built so one behavior is visible and, where possible, the correct answer is known analytically; they power the walkthrough, the demos and the test suite.

### 12.1 Delivery

- A generator module `ecw.synth` with one function per dataset; every parameter (n, prevalence, separation, seed) is an argument, so tests can generate any size.
- Pre-generated copies ship with the app in `.csv` and `.xlsx`, fixed seed 20261120.
- Each dataset has a sidecar `<id>.truth.json` with its generating parameters and ground truth: analytical AUC per feature, optimal threshold or band, optimal linear direction, true rule, and the warnings the validator must raise.
- Notation: d′ = (μ₊ − μ₋) / σ for equal-variance Gaussian classes; then AUC = Φ(d′ / √2) and the Youden-optimal threshold is the midpoint of the means.

### 12.2 Catalog

| ID | Name | n / prevalence | Generating model | Ground truth | Demonstrates |
| --- | --- | --- | --- | --- | --- |
| D01 | clean\_separable | 2,000 / 50% | f1: neg N(0,1), pos N(4,1); f2 noise N(0,1) | AUC(f1) = 0.998, Youden t = 2.0 | First ROC, a near-perfect feature |
| D02 | gaussian\_ladder | 5,000 / 50% | Six features with d′ = 0, 0.5, 1, 1.5, 2, 3; unit variance | AUC = 0.500, 0.638, 0.760, 0.856, 0.921, 0.983; t = d′/2 | Feature ranking, AUC accuracy |
| D03 | inverted\_direction | 3,000 / 50% | f1: neg N(0,1), pos N(−1.5,1) | AUC = 0.856 with x ≤ t, t = −0.75 | Direction detection |
| D04 | band\_feature | 4,000 / 50% | road\_angle: pos N(0, 0.5²), neg N(0, 2²) | Single-threshold AUC ≈ 0.5; optimal band \|x\| ≤ 0.860, TPR 0.915, FPR 0.333 | Band thresholds |
| D05 | rare\_events | 10,000 / 1% | f1 d′ = 2; f2 d′ = 1; 3 noise features | AUC(f1) = 0.921; accuracy of "always false" = 99% | PR curve, accuracy trap, wide CIs |
| D06 | weak\_features\_combine | 5,000 / 50% | f1, f2, f3 independent, each d′ = 1 | Single AUC 0.760; best 2-feature AUC 0.841; 3-feature 0.890; optimal weights equal | Linear combination gains |
| D07 | suppressor | 5,000 / 50% | Mean shift (1, 0); shared covariance with ρ = 0.8 | AUC(f1) = 0.760, AUC(f2) = 0.500; combined 0.881; w ∝ (1, −0.8) | A useless-alone feature helps |
| D08 | redundant\_pair | 5,000 / 50% | f1 d′ = 1.5; f2 = f1 + N(0, 0.2²) | Combined AUC = single AUC = 0.856 | Collinearity warning, "no significant gain" verdict |
| D09 | and\_rule | 5,000 / \~21% | distance\_m \~ U(0, 60), angle\_deg \~ U(−5, 10); true iff distance < 20 AND angle > 2; 5% labels flipped | True rule; max accuracy ≈ 95% | Rule search, depth-2 tree |
| D10 | xor | 4,000 / 50% | x1, x2 \~ N(0,1); true iff x1·x2 > 0; 5% flipped | Linear AUC ≈ 0.5; tree or x1·x2 term recovers it | Limits of linear models, interaction terms |
| D11 | unequal\_variance | 4,000 / 50% | pos N(1, 2²), neg N(0, 1) | Binormal ROC with a, b known; outside-band beats a single threshold | Non-concave ROC, band (outside) |
| D12 | discrete\_ties | 3,000 / 50% | Integer counts: pos Poisson(3), neg Poisson(1.5) | Exact AUC from the PMFs (computed in truth file) | Ties, diagonal ROC segments, threshold placement |
| D13 | dirty\_data | 2,000 / 50% | D02 plus 3% NaN, 0.5% ±inf, −999 sentinel in 6% of one column, "N/A" strings, a constant column, labels "Yes"/"no" mixed case, 2 missing labels, 15 duplicate rows | Exact list of warnings V2–V10 and affected row counts | Validation and handling choices |
| D14 | grouped\_leakage | 200 clips × 25 events | Shared clip offset (σ = 1.5) on all features; label probability depends on a clip latent; weak event-level signal | Row-split vs group-split gap for depth-4 trees; row bootstrap CIs too narrow | Grouped split and bootstrap (optional group column) |
| D15 | day\_night\_shift | 6,000 / 20% | Metadata `lighting` (70% day); d′ = 2.0 by day, 0.8 at night | Per-slice AUC 0.921 / 0.714 | Slice analysis (optional metadata column) |
| D16 | small\_sample | 60 / 50% | f1 d′ = 1 | AUC 0.760; large CI; unstable threshold | Uncertainty warnings, stability panel |
| D17 | adas\_like\_mix | 8,000 / 15% | 40 features with ADAS-style names and units: 5 informative (d′ 0.5–2.5), 1 inverted, 1 band, 1 redundant pair, 1 suppressor pair, 29 noise; 2% missing | Per-feature analytical AUCs; Bayes-optimal linear direction for the Gaussian part | Main walkthrough dataset, end-to-end demo |
| D18 | large\_perf | 100,000 / 10% | Same model as D17 | As D17 | Performance tests (10× the expected size) |

Datasets D14 and D15 carry optional group and metadata columns. They demonstrate features that switch on only when such columns exist; the other sixteen have only features and a label, matching the expected real input.

## 13. Walkthrough for new engineers

A new engineer completes the core path (tutorials T1–T5) in about 45 minutes on synthetic data and ends able to produce a defensible threshold and report on their own data.

### 13.1 Mechanics

- Offered on first launch and from Home ("Start walkthrough"); always resumable from where the user stopped.
- Runs in a sandbox session that is separate from the user's own sessions.
- Each step highlights one UI element with an overlay and a short instruction. Two modes per step: **Show me** (the app performs the action) and **Let me do it** (the app waits and checks the user's action).
- Checkpoint questions are answered by reading the app (e.g., "Which feature has the highest AUC?"). Answers are checked against the session state, and a wrong answer gets a hint, not a block.
- Tutorial content lives in YAML files (steps, target element IDs, expected state), so tutorials can be edited without code changes and run as end-to-end tests.

### 13.2 Tutorials

| ID | Title | Dataset | What the user does | What they should take away | Time |
| --- | --- | --- | --- | --- | --- |
| T1 | Your first ROC curve | D02 | Load, map columns, read the profile, open the top feature | What TPR, FPR and AUC mean; how class overlap shapes the curve | 8 min |
| T2 | Choosing a threshold | D17 | Compare Youden vs target FPR = 1%, drag the slider, read the confusion matrix | A threshold is a trade-off; the criterion encodes what you care about | 10 min |
| T3 | Rare events | D05 | Compare accuracy vs PR curve, set deployment prevalence | Accuracy misleads with imbalance; precision depends on prevalence | 8 min |
| T4 | Direction and bands | D03, D04 | Find an inverted feature, fit a band | Not every feature works as "bigger means true" | 7 min |
| T5 | Honest evaluation | D17, D16 | Split with the bar, read the checks, evaluate on test once, read the stability panel | Why test data is used once; how small data makes thresholds unstable | 12 min |
| T6 | Combining features | D06, D07, D08 | Fit logistic regression, read the comparison panel, inspect coefficients in original units | When combination helps, when it does not, and how to tell | 12 min |
| T7 | Rules and nonlinear models | D09, D10 | Run rule search and a depth-2 tree; add an interaction term | When rules beat lines; what linear models cannot do | 10 min |
| T8 | Messy data | D13 | Resolve every validation warning | What the validator catches and what each handling choice does | 6 min |
| T9 | Leakage and slices (expert) | D14, D15 | Compare random vs grouped split; run slice analysis | Correlated events inflate results; one overall number hides weak conditions | 10 min |

T1–T5 form the core path; T6–T9 are optional. Completing a tutorial marks it on Home.

## 14. Test plan

Correctness is established three ways: against reference libraries (exact match), against analytical ground truth from the synthetic sets (statistical tolerance), and against mathematical properties that must always hold (property-based tests). UI, report and tutorials are covered by end-to-end tests.

### 14.1 Test levels and gates

| Level | Tool | Runs | Pass gate |
| --- | --- | --- | --- |
| Unit | pytest | Every commit | 100% pass; engine line coverage ≥ 90%, branch ≥ 80% |
| Property-based | Hypothesis | Every commit (200 examples), nightly (5,000) | 100% pass |
| Reference comparison | pytest vs scikit-learn, SciPy | Every commit | Exact match within stated tolerance |
| Statistical validation | pytest + Monte Carlo | Nightly | All tolerances met (14.4) |
| API integration | pytest + FastAPI test client | Every commit | 100% pass |
| End-to-end UI | Playwright (Chromium, Firefox) | Every merge to main; nightly full | 100% pass; zero serious axe-core accessibility violations |
| Report | Snapshot + content checks | Every merge to main | Numbers equal engine output; layout snapshot unchanged or approved |
| Performance | pytest-benchmark + Playwright traces | Nightly | Budgets in section 15 |
| Security | Network capture during E2E | Every merge to main | Zero outbound connections |
| Usability | Moderated sessions | Before each release | Criteria in 14.8 |

### 14.2 Reference comparison tests

| ID | Test | Expected | Tolerance |
| --- | --- | --- | --- |
| R1 | AUC vs `sklearn.metrics.roc_auc_score` on D01–D18 and 1,000 random datasets | Equal | 1e-12 |
| R2 | ROC points vs `roc_curve(drop_intermediate=False)` | Identical arrays | 1e-12 |
| R3 | Average precision vs `average_precision_score` | Equal | 1e-12 |
| R4 | AUC = Mann–Whitney U / (n₊ n₋) via `scipy.stats.mannwhitneyu` | Equal | 1e-12 |
| R5 | DeLong variance and paired test vs a vetted reference implementation and published worked examples | Equal | 1e-6 |
| R6 | Wilson intervals vs `statsmodels.stats.proportion.proportion_confint(method='wilson')` | Equal | 1e-10 |
| R7 | Logistic regression and LDA coefficients vs scikit-learn with identical settings | Equal | 1e-6 relative |
| R8 | Original-unit formula (8.5) vs the standardized pipeline, predictions on 10,000 rows | Identical scores | 1e-9 |
| R9 | Generated Python and C snippets (C compiled in CI) vs engine predictions on 10,000 rows | Identical labels; scores within 1e-9 (double) | Exact labels |

### 14.3 Property-based tests

| ID | Property |
| --- | --- |
| P1 | AUC is unchanged by any strictly increasing transform of the feature |
| P2 | Swapping the labels, or negating the feature, gives 1 − AUC |
| P3 | Row order does not change any result |
| P4 | Duplicating every row leaves all rates and AUC unchanged and doubles all counts |
| P5 | TP + FN = P and FP + TN = N at every threshold |
| P6 | TPR and FPR are non-increasing as the threshold rises (x ≥ t rule) |
| P7 | ROC starts at (0, 0), ends at (1, 1); AUC ∈ \[0, 1\] |
| P8 | Under a strictly increasing transform g, the chosen threshold maps to g(t) (up to the midpoint convention) |
| P9 | Target-FPR criterion: in-sample FPR ≤ α always; no other threshold has FPR ≤ α and higher TPR |
| P10 | Every criterion's chosen point lies on the ROC (or band Pareto front) |
| P11 | Same seed → identical splits, bootstraps and models; different seed → different splits |
| P12 | Stratified split: each part's class counts within ±1 of the exact proportion |
| P13 | Grouped split: no group ID appears in two parts |
| P14 | Bootstrap CI contains the point estimate (percentile method, B ≥ 200) |

### 14.4 Statistical validation against ground truth

Tolerances are derived from the estimator's standard error at the test's n. Thresholds marked \* are initial values, to be confirmed by a 500-replication Monte Carlo run and frozen in `truth.json`.

| ID | Dataset | Check | Pass criterion |
| --- | --- | --- | --- |
| S1 | D02 | Each feature's AUC vs Φ(d′/√2) | Within 3 × DeLong SE in ≥ 99% of 500 replications |
| S2 | D02, D16 | 95% AUC CI coverage | Coverage ∈ \[0.93, 0.97\] over 500 replications |
| S3 | D02 | Wilson and bootstrap CI coverage for TPR at a fixed threshold | Coverage ∈ \[0.93, 0.97\] |
| S4 | D02 | Youden threshold vs d′/2 | \|t̂ − t\*\| ≤ 0.15\* (n = 5,000) |
| S5 | D17 | Target FPR = 1% chosen on Train, measured on a fresh 100,000-row draw | Realized FPR ≤ 1% + 3 × SE of the Train estimate in ≥ 95% of replications |
| S6 | D03 | Direction auto-detection | "Lower is positive" in 100% of replications |
| S7 | D04 | Band edges vs ±0.860; J vs 0.582 | Edges within ±0.10\*; J within 0.03\* |
| S8 | D06 | Logistic regression direction vs (1, 1, 1); validation AUC vs 0.890 | Cosine similarity ≥ 0.99; AUC within 0.015\* |
| S9 | D07 | Weight ratio w₂/w₁ vs −0.8; combined AUC vs 0.881 | Ratio within ±0.10\*; AUC within 0.015\* |
| S10 | D08 | Model vs best single feature, paired DeLong | p > 0.05 in ≥ 90% of replications; collinearity warning raised |
| S11 | D09 | Depth-2 tree and rule search recover the true rule | distance threshold within ±1.5, angle within ±0.5; AND structure found |
| S12 | D10 | Linear vs tree vs interaction model | Linear AUC < 0.55; depth-2 tree and x1·x2 model AUC > 0.90 |
| S13 | D11 | Binormal ROC shape | Empirical ROC within the 95% simultaneous band of the analytical curve |
| S14 | D12 | Exact AUC with ties | Matches the PMF-derived value within 3 × SE; diagonal segments present |
| S15 | D14 | Leakage detection | Grouped bootstrap CI width ≥ 1.5× row bootstrap width; leakage warning fires for row split with group column mapped |
| S16 | D15 | Slice analysis | Night slice flagged in ≥ 95% of replications; per-slice AUCs within 3 SE of truth |
| S17 | D05 | Imbalance handling | PR curve promoted; accuracy-trap note shown; AP within 3 SE of Monte Carlo truth |

### 14.5 Validation and edge-case tests

| ID | Input | Expected |
| --- | --- | --- |
| E1 | D13 | Exactly the warnings and row counts listed in its truth file |
| E2 | Label with one class only | Error V2/V3, no analysis offered |
| E3 | Label with three values | Error V2 listing the values and counts |
| E4 | Constant feature | AUC = 0.5, warning V9, excluded from ranking |
| E5 | Perfect separation | AUC = 1; threshold between the classes; logistic regression converges via regularization with a warning |
| E6 | All values tied across classes | Single diagonal ROC segment, AUC = 0.5 |
| E7 | n = 2 per class | Error V3 below 10 rows; no crash at any n |
| E8 | Values near ±1e300, −0.0, subnormals | No overflow; thresholds printed correctly |
| E9 | Two unique values in a feature | Exactly one non-trivial threshold |
| E10 | Excel with several sheets, merged header cells, formulas | Sheet picker; computed values read; merged headers flagged |
| E11 | CSV with BOM, semicolon delimiter, Windows line endings, decimal comma | Parsed correctly or a clear error |
| E12 | 50 MB file | Accepted under the size limit or refused with a clear message (section 15) |
| E13 | Target FPR unreachable | Message plus nearest achievable point |
| E14 | Rounding coefficients to 1 significant digit | Metric change displayed; export uses rounded values |

### 14.6 End-to-end UI tests

- Each tutorial T1–T9 runs in Show-me mode and in Let-me-do-it mode with scripted user actions; all checkpoints pass.
- Full analysis path on D17: load → map → profile → threshold at FPR 1% → split → logistic regression → evaluate on test → HTML, PDF and JSON export; the exported numbers match the API responses.
- Linked-state test: moving the slider updates the histogram line, ROC point, PR point, confusion matrix, metric cards and status strip within 100 ms.
- Expert toggle: state is preserved across ten random toggles mid-analysis.
- Undo/redo of 20 random actions returns to the identical state (session JSON diff is empty).
- Session save, app restart, reload: identical results.
- Keyboard-only run of the T2 flow.

### 14.7 Report tests

- Every number in the report is checked against the engine output for the same session (no stale or recomputed values).
- Each warning type, when triggered, appears as a caveat on page 1.
- PDF renders for D01, D05, D17 analyses; D17 standard analysis is 6–10 pages; no figure or table split across a page break without a continued header.
- HTML report opens with networking disabled and shows all charts.

### 14.8 Usability acceptance

- Five engineers new to the tool complete T1–T5 without outside help.
- At least 4 of 5 then produce a report on D17 with a target-FPR threshold in under 30 minutes.
- System Usability Scale score ≥ 75.
- At least 4 of 5 correctly explain TPR, FPR and precision in their own words after T1–T3.

## 15. Non-functional requirements

The app must feel instant on the expected data size (thousands of rows, \~40 features), with headroom to 100,000 rows.

| Area | Requirement |
| --- | --- |
| Interactive latency | Slider update ≤ 100 ms at 10,000 rows; ≤ 300 ms at 100,000 rows |
| Analysis latency | Feature ranking for 40 features ≤ 1 s at 10,000 rows; logistic regression fit ≤ 2 s; rule search over all feature pairs ≤ 30 s with progress shown |
| Bootstrap | B = 200 ≤ 2 s; B = 2,000 ≤ 20 s at 10,000 rows, cancellable |
| Report | HTML ≤ 5 s; PDF ≤ 20 s |
| File limits | Up to 200 MB or 1,000,000 rows × 500 columns accepted; above that, a clear refusal |
| Memory | ≤ 2 GB RAM at 100,000 rows |
| Platforms | Linux and Windows 10/11 (macOS best effort); Chrome, Edge, Firefox latest two versions |
| Offline | Fully functional with no network; zero outbound requests |
| Determinism | Same input, settings and seed → bit-identical numbers on the same platform; ≤ 1e-9 difference across platforms |
| Reliability | No unhandled exception reaches the UI; every error has a message and a suggested action |
| Persistence | Sessions autosave every 30 s and on every committed change |
| Maintainability | Engine has no UI dependencies; metric definitions and tutorial content live in data files; typed Python (mypy strict) and TypeScript strict mode |
| Documentation | User guide generated from the metric catalog and tutorials; developer guide for adding a criterion, metric or model family |
| Versioning | Semantic versioning; session files carry the app version and are migrated forward |

## 16. Release plan and open questions

v1 delivers the full single-feature workflow, honest splitting, linear models with simple rules, the explanation layer, synthetic data, the core walkthrough and the report; v2 adds the advanced optimizers and deeper diagnostics.

| Capability | v1 | v2 |
| --- | --- | --- |
| Ingestion, mapping, validation, profile | ✓ |  |
| Single feature: threshold, band, ROC, PR, all criteria, interactive view, ranking | ✓ |  |
| Metric catalog and explanations, guided and expert modes | ✓ |  |
| Splits: stratified, random, visual bar, test lock, checks | ✓ |  |
| Splits: grouped, time-ordered, manual brush, k-fold CV | Grouped and k-fold | Time-ordered, manual brush |
| Uncertainty: DeLong, Wilson, bootstrap, stability panel | ✓ |  |
| Models: logistic regression, LDA, two-feature rules, decision tree, interaction terms | ✓ |  |
| Models: linear SVM, direct operating-point optimizer, boosted-tree ceiling |  | ✓ |
| Coefficient rounding, JSON and Python export | ✓ |  |
| C snippet export |  | ✓ |
| Error table, feature-quantile slices | ✓ |  |
| Metadata slices |  | ✓ |
| Report: HTML and JSON | ✓ |  |
| Report: PDF | ✓ |  |
| Synthetic datasets D01–D13, D16–D18 | ✓ |  |
| Synthetic datasets D14, D15 |  | ✓ |
| Tutorials T1–T6, T8 | ✓ |  |
| Tutorials T7, T9 |  | ✓ |

### Open questions

- [ ] Is the visual split defined in section 7.2 what you had in mind, or did you mean something else by "manually and visually"?
- [ ] Do events in real files come from the same clips or drives? If so, a group ID column should be requested from the video detection team, since grouped splits are the main protection against optimistic results.
- [ ] Which deployment target consumes the exported rule: Python, C/C++, or a configuration file? This sets the export formats and any fixed-point constraints.
- [ ] Is there a standard false-alarm budget (e.g., FPR or false alarms per hour) that should be the default criterion?
- [ ] Should sessions be shareable between engineers (exported session file), or is the report the only artifact that moves?
- [ ] Supported operating systems: confirm Linux and Windows.
