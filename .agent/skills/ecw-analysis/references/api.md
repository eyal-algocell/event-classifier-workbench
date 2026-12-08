# ECW HTTP API reference

Every route the web app uses, with its request body and the shape of its answer, recorded
from real calls on synthetic dataset D17 (8,000 rows, 40 features). `"..."N` means a list
of N items was shortened here. Writes marked **rev** need `"revision"` (pass `"auto"`).

Contents: [Session](#session) · [Load](#load) · [Profile](#profile) ·
[Single feature](#single-feature) · [Split](#split) · [Uncertainty and tasks](#uncertainty-and-tasks) ·
[Models](#models) · [Diagnostics](#diagnostics) · [Test](#test) · [Report and export](#report-and-export) ·
[Help and catalog](#help-and-catalog) · [Criteria](#criteria)

## Session

| Call | Body / query | Answer |
| --- | --- | --- |
| `GET /api/health` | | `{"status": "ok", "version"}` |
| `GET /api/session` | | `{session_id, dataset_name, rows, split_version, seed, mode, revision, can_undo, can_redo, has_mapping, n_models, acknowledged, sandbox, config}` |
| `POST /api/session/undo`, `/redo` | rev | session summary |
| `POST /api/session/save` | | `{path, revision}` |
| `GET /api/sessions` | | `{"sessions": [{id, dataset_name, rows, updated, sandbox}]}` |
| `POST /api/sessions/{id}/open` | | dataset answer (see Load) |
| `PUT /api/seed` | `{"seed": 7}` rev | session summary |
| `PUT /api/settings` | `{"target_fpr": 0.01, "deployment_prevalence": 0.05}` rev | session summary |
| `PUT /api/session/mode` | `{"mode": "guided"\|"expert"}` | session summary (preference, not an undo step) |
| `POST /api/warnings/ack` | `{"key", "about", "step": "load"\|"profile"\|"single"\|"split"\|"combine"\|"report"}` rev | session summary; `acknowledged` lists it |

## Load

`POST /api/dataset/synthetic {"id": "D17"}`, `POST /api/dataset?name=file.csv` (raw file
bytes, `application/octet-stream`; in Python `ecw.upload(path)`, CLI `--upload path`),
`GET /api/dataset` all answer:

```json
{"session_id": "478c5951779b", "revision": 0,
 "dataset": {"name": "D17", "original_name": "D17.csv", "rows": 8000, "columns": ["lead_decel_mps2", "...41"]},
 "needs_sheet": false,
 "preview": {"columns": ["row_id", "...42"], "rows": [[2, "...42"], "...50"]},
 "mapping": {"label": "label", "label_values": ["0", "1"], "positive": "1", "negative": "0",
             "needs_confirmation": false, "notes": [["binary_column", "Column has exactly two values.", "label=0|1"]],
             "roles": {"ambient_temp_c": "feature", "...": "feature|group|time|metadata|ignore"}},
 "findings": [{"rule", "severity", "message", "rows", "columns", "details"}],
 "analysis_allowed": true, "label_counts": {"0": 6800, "1": 1200},
 "handling": {}, "handling_summary": [{"feature", "missing", "infinite", "sentinel", "non_numeric"}]}
```

- Workbook with several sheets: `needs_sheet: true`; then `POST /api/dataset/sheet {"sheet": "Sheet2"}`.
- `PUT /api/mapping {"mapping": <the whole mapping object, edited>}` rev. Returns the dataset answer.
- `PUT /api/handling {"handling": {"missing": {"f": "exclude"|"impute_median"|"drop_row"}, "infinite": {"f": "missing"|"clip"}, "sentinel_is_missing": {"f": true}}}` rev. Defaults: exclude, missing, keep.
- Acknowledge a finding: `POST /api/warnings/ack {"key": finding.rule, "about": ",".join(finding.columns), "step": "load"}` rev.

## Profile

All descriptive, on all data (`data_part: "all data, descriptive only"`).

- `GET /api/profile` → `{"summary": {rows, features, n_pos, n_neg, ratio, prevalence, missing_total}, "features": [{feature, min, max, mean, median, std, unique, missing_pct, auc, ks, excluded}]}`
- `GET /api/profile/correlation` → `{"order": [...40], "matrix": [[...40]], "method": "spearman"}`
- `GET /api/profile/feature/{name}` → histogram `edges`, `pos_counts`, `neg_counts`, KDE `kde_grid`/`pos_kde`/`neg_kde`, `pos_box`/`neg_box` `{q1, median, q3, whisker_low, whisker_high, outliers}`

## Single feature

- `GET /api/ranking` → `{"rows": [{feature, auc_corrected, auc_ci, auc_label, direction, pauc, ks, tpr_at_target_fpr, target_fpr_used, missing_pct, unavailable, warnings}], "part"}` sorted best first.
- `POST /api/roc {"feature", "part"?, "direction_mode"?: "auto"|"upper"|"lower", "pauc_alpha"?}` →
  `{feature, part, n, direction, auto, badge, auc, auc_label, auc_ci, pauc: {raw, standardized, alpha}, ap, roc: {fpr, tpr}, pr: {recall, precision}, grid: {thresholds, tp, fp, P, N}}`.
  Curve arrays are `{"dtype", "b64"}` (base64 little-endian numpy arrays): decode with
  `np.frombuffer(base64.b64decode(a["b64"]), dtype=a["dtype"])`.
- `POST /api/distribution {"feature", "part"?}` → same shape as the profile feature.
- `POST /api/threshold {"feature", "criterion", "params", "index"?, "value"?, "direction_mode"?, "commit": false|true, "revision"?}`
  (rev only when `commit: true`) →
  ```json
  {"feature": "lead_decel_mps2", "part": "all data", "direction": "upper", "criterion": "target_fpr",
   "params": {"alpha": 0.01}, "index": 774, "grid_size": 7991, "threshold": 4.7874195, "value": 0.589,
   "rule": "lead_decel_mps2 ≥ 4.7874", "feasible": true, "message": null, "nearest_achievable": null,
   "sentence": "At this threshold, out of 1,000 false events, 10 are flagged…"}
  ```
  `value` is the criterion's objective (here the TPR). `feasible: false` comes with
  `message` and `nearest_achievable`. `"value": x` places the threshold by hand.
- `GET /api/threshold?feature=f`, `GET /api/operating-point?feature=f` → the committed point (same shape).
- `POST /api/band {"feature", "mode": "inside"|"outside", "a", "b", "commit"}` (rev when committing); `POST /api/band/clear {"feature"}` rev.

## Split

`POST /api/split {"mode": "stratified"|"random"|"grouped", "proportions": [60, 20, 20], "seed"?, "preview": true}` →

```json
{"config": {"mode": "stratified", "train": 60.0, "validation": 20.0, "test": 20.0, "seed": 20261120, "k": null},
 "parts": [{"name", "rows", "positives", "negatives", "prevalence"}],
 "histograms": {...}, "checks": [{"key", "status", "message", "details"}],
 "versions": [], "active_version": null, "revision": 3, "blocks_fit": false}
```

Confirm with the same body plus `"confirm": true, "revision": "auto"`; the answer adds
`"version": 1`. Each confirmed split is a new version; models and the Test log record it.

## Uncertainty and tasks

- `POST /api/uncertainty {"target": {"feature": f}, "refine"?: true}` → `{feature, part, B, threshold, band, point, fixed: {tpr|fpr|tnr|fnr|precision|npv|accuracy|f1|fbeta|mcc: {estimate, ci, widened, n_failed}}, curve: {pauc, pauc_standardized, tpr_at_target_fpr: {...}}, roc_band: {grid, lower, upper, empirical}, stability...}`. B = 200 inline; `refine` runs B = 2,000 as a task.
- Tasks: a 202 answer `{"task_id"}`; `GET /api/tasks/{id}` → `{status: queued|running|done|failed|cancelled, progress, result, error, action}`; `DELETE /api/tasks/{id}` cancels. The client waits for you.

## Models

All need a confirmed split; fitted on Train, threshold chosen on Validation.

- `POST /api/selection/l1 {"features"?}` → `{"features", "path": [{C, features, val_auc, val_pauc, over_limit}], "part"}`
- `POST /api/selection/stepwise {"features"?}` → `{"selected": [...], "stopped": "gain_below_0.005", "trace": [{step, features, score, gain}]}`
- `POST /api/model/fit {"family", "features", "settings"?, "criterion"?: {"name", "params"}, "name"?}` rev. Families and settings:
  - `logistic`: `C` (omit → tuned on Validation), `l1_ratio`, `class_weight`, `preprocess`
  - `lda`: `shrinkage` (default `"auto"`)
  - `tree`: `depth` (default 2), `min_leaf`, `class_weight`
  - `rules`: `{"rule": "<a rule string from rule search>"}`
  - `manual_line` / `manual_rule`: use `POST /api/two-feature/manual` instead
  Answer (logistic):
  ```json
  {"id": "m1", "name": "m1", "family": "logistic", "features": [...5], "settings": {"C": 1.0}, "warnings": [],
   "validation": {"confusion": {"counts", "row_pct"}, "metrics": [{"key", "value", "ci"}], "auc": 0.9977},
   "part": "fitted on Train, threshold chosen on Validation",
   "formula": "score = -22.9855 + 1.83183·lead_decel_mps2 + …", "intercept": -22.98, "threshold": -1.51,
   "terms": [{kind, features, coef, label}], "transforms": {...}, "medians": {...}}
  ```
  Tree/rules answers have `rule` and `impute` instead of `formula`/`terms`.
- `POST /api/rule-search {"features"?, "criterion"?: {"name", "params"}}` (task) → `{"criterion", "pairs_evaluated", "candidates": [{rule, score, train, validation}], "part": "searched on Train, checked on Validation"}`
- `GET /api/models` → `{"models": [...], "comparison": {"baseline": "<best feature>", "rows": [{name, role, n_features, auc, auc_ci, pauc, tpr_at_target_fpr, delta, p_auc, p_pauc, p_tpr}], "roc", "verdict": "The 5-feature model catches 30 more true events per 100 at t…", "part": "Validation", "target_fpr"}}`
- `GET /api/model/{id}/rounding?digits=3` → `{digits, formula, threshold, changes: {auc|tpr|fpr|youden_j: {before, after, delta}}, threshold_crossed}`
- `POST /api/two-feature/manual {"kind": "line"|"rule", "x", "y", "p1", "p2", "positive_side"}` or `{"kind": "rule", "op1", "t1", "op2", "t2", "combine": "AND"|"OR"}`, `"name"?` rev → a model.

## Diagnostics

- `GET /api/errors?target=model:m1&part=validation&tab=all|fp|fn|near&offset=0` → `{"columns", "rows": [{row_id, label, prediction, score, margin, margin_train_std, <features>}], "total", "offset", "tab", "delta", "part", "counts": {fp, fn, near, all}}` (`limit` rows a page, default 100, max 1,000)
- `GET /api/errors.csv?target=…&part=…` → CSV text (UTF-8 with BOM); save with `--out`.
- `GET /api/slices?target=model:m1&feature=f` → `{"slices": [{label, low, high, n, n_pos, n_neg, prevalence, tpr, tpr_ci, fpr, fpr_ci, tpr_flag}], "feature", "part": "validation"}`
- `GET /api/two-feature?model=m1&x=f1&y=f2` → `{x, y, x_range, y_range, held_at_median, density: {pos, neg, levels}, boundary: {kind, segment}, part}`

## Test

- `POST /api/model/evaluate {"config_name": "final", "target": {"model": "m1"} | {"feature": "f"}}` rev →
  `{"results": {"target", "confusion", "metrics": [{key, value, ci}], "auc"}, "evaluation_count": 1, "warning": null, "revision"}`.
  From the second call on: `warning` = "Repeated test evaluations bias the result. Use validation to compare options.", and `results.warnings` has `test_reused`.
- `GET /api/test-log` → `{"entries": [{n, timestamp, config_name, config, split_version, results}]}`

## Report and export

- Needs a committed single-feature operating point (`POST /api/threshold` with `commit: true`, or a band); otherwise 409 `no_operating_point`.
- `POST /api/report {"format": "html"|"json"|"pdf", "sections"?, "notes"?: {section: text}, "author"?}`.
  Sections: `summary, data, split, screening, operating_point, models, errors, test_log, glossary, reproducibility` (default all). Unknown keys are refused, so a caveat cannot be dropped.
  - `html` → the HTML text; `json` → `{"schema_version": 1, "report": {...}, "classifier": {...}, "summary": {...}, ...}` (undefined numbers are `null` with `reason: "undefined"`)
  - `pdf` → task → `{"file": "<token>.pdf", "filename", "pages"}`; fetch `GET /api/report/file/{token}`. `ecw.download_report("pdf", path)` and CLI `--out` do both steps.
- `GET /api/model/{id}/export?format=json` → deployable definition `{schema_version, kind, features, model: {transforms, medians, terms, intercept, threshold, direction}, criterion, split_version, seed, data_sha256, validation_metrics, missing_policy, ecw_version, sha256}`
- `GET /api/model/{id}/export?format=python` → a standalone Python snippet that evaluates the classifier.

## Help and catalog

- `GET /api/catalog` → every metric: `{key: {name, aliases, meaning, formula, your_data, when_it_matters, pitfall}}`
- `GET /api/explain/{metric}?target=feature:f|model:m1` → the catalog entry plus `your_data: {formula: "707 / (707 + 493) = 58.9%", sentence: "707 of 1,200 true events are caught"}`
- `GET /api/synthetic` → `{"datasets": [{id, name, demonstrates, n, prevalence}]}`
- Tutorials (`/api/tutorials...`) drive the web walkthrough; not useful from code.

## Criteria

`criterion` and its `params` for `/api/threshold`, model fits and rule search:

| criterion | params | picks |
| --- | --- | --- |
| `youden` | | max TPR − FPR (default) |
| `target_fpr` | `alpha` | max TPR with FPR ≤ alpha |
| `target_tpr` | `beta` | min FPR with TPR ≥ beta |
| `closest_01` | | closest to the (0, 1) corner |
| `max_balanced_accuracy` | | max (TPR + TNR) / 2 |
| `target_precision` | `p`, `prevalence`? | max TPR with precision ≥ p (at the deployment prevalence if given) |
| `max_fbeta` | `beta` (default 1) | max F-beta |
| `max_mcc` | | max Matthews correlation |
| `min_cost` | `c_fp`, `c_fn`, `prevalence`? | min expected cost |
| `eer` | | FPR = FNR |
| `manual` | `index` | the grid point you name |
