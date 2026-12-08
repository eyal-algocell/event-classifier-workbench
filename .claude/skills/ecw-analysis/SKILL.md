---
name: ecw-analysis
description: Run ECW (Event Classifier Workbench) analyses from the terminal or Python, without the web app. Use this whenever the user wants to find or defend a threshold, band, rule or small model that separates true from false events in a CSV/Excel table, rank features by AUC, choose an operating point by a criterion (Youden, target false-alarm rate, cost, precision...), split Train/Validation/Test, bootstrap confidence intervals, fit logistic/LDA/tree/rule models, open the Test set, export the HTML/PDF/JSON report or the deployable classifier, or replay any step of the ECW web interface from code. Trigger even if the user only says "analyse this labelled data with ECW", "what threshold should I use for feature X", "make the ECW report", or mentions `ecw api` / `ecw.agent`.
---

# ECW analysis from code

ECW is a local tool; its web app is a thin layer over an HTTP API. You drive the same API
from a terminal or Python, so every capability of the interface is available, and the
session, undo/redo, Test-set log and report behave exactly as for a person in the browser.

Confidentiality is a hard rule of the project: ECW only talks to 127.0.0.1, and the client
refuses any other address. Never upload a user's data anywhere, never paste rows of it
into a web service, and keep outputs (reports, CSVs) on disk in the user's project.

## Two ways in

Run from the ECW repository (or any environment where `ecw` is installed). Always use
`uv run ...` in the repo; bare `python` may not be the right interpreter.

**1. Python, for anything longer than a few calls (preferred).** One process, one
in-process server on a free loopback port, no state files:

```python
from ecw.agent import Client, EcwApiError

with Client() as ecw:  # Client("http://127.0.0.1:8765") attaches to a running `ecw serve`
    ecw.post("/api/dataset/synthetic", json={"id": "D17"})  # or ecw.upload("data/events.csv")
    rows = ecw.get("/api/ranking")["rows"]
    ...
```

Write the script to a file in the user's project (or a scratch dir) and run it with
`uv run python script.py`. Methods: `get(path, **query)`, `post(path, json=...)`,
`put(...)`, `delete(path)`, `upload(file)`, `download_report(fmt, out, **options)`,
`revision()`, `wait(task_id)`.

**2. `ecw api` CLI, for one-off calls and exploring.** Each call prints
`{"status": ..., "body": ...}` and exits 1 on an error (status 0 when the error
is in the command itself, e.g. a malformed `--json`):

```
uv run ecw api POST /api/dataset/synthetic --json '{"id": "D17"}'
uv run ecw api GET /api/ranking
uv run ecw api POST /api/threshold --json '{"feature": "lead_decel_mps2", "criterion": "target_fpr", "params": {"alpha": 0.01}, "commit": true, "revision": "auto"}'
uv run ecw api POST /api/dataset --upload data/events.csv
uv run ecw api GET /api/errors --query target=model:m1 --query part=validation
uv run ecw api POST /api/report --json '{"format": "pdf"}' --out out/report.pdf
```

Each CLI call starts its own server; the session the previous call used is reopened
automatically (remembered in `<ECW_HOME>/agent.json`). Use `--url http://127.0.0.1:8765`
to talk to a running `ecw serve` instead (then the browser and you share one session).
`--json-file body.json` avoids shell quoting problems (PowerShell especially).

## Conventions the API enforces

- **Writes carry `revision`.** Pass `"revision": "auto"` and the client fills in the
  current one. A 409 `stale_revision` means something else changed the session; re-read.
- **Background tasks** (PDF report, rule search, `refine` bootstrap) answer 202 with a
  `task_id`; the client waits and returns the result. With `--no-wait --url http://127.0.0.1:PORT` (a running `ecw serve`) you get the id and poll `GET /api/tasks/{id}` yourself; without `--url` it is refused, because the server ends with the command.
- **Errors** are `{"error": {"code", "message", "action"}}`; in Python they raise
  `EcwApiError` with `.status .code .message .action`. Read `action`: it says what to do.
- **Targets** in queries are `feature:<name>` or `model:<id>`; in JSON bodies they are
  `{"feature": name}` or `{"model": id}`.
- **Which data part a number comes from** is in every answer (`part` / `data_part`).
  Before a split, everything is "all data"; after, single-feature numbers come from Train
  (thresholds) and Validation (comparisons). Quote the part when you report a number.

## The workflow

Follow the order of the web app's guided mode. Each step lists the calls; the full
request/response shapes are in `references/api.md` (read it before calling a route you
haven't used yet).

1. **Load** — `POST /api/dataset/synthetic {"id"}` or upload a CSV/TSV/XLSX/XLS (an
   Excel file with several sheets answers `needs_sheet: true`; then
   `POST /api/dataset/sheet {"sheet"}`). Check the answer:
   - `mapping`: label column, `positive`/`negative` values, each column's role
     (`feature`, `group`, `time`, `metadata`, `ignore`). If `needs_confirmation` is true or a role is
     wrong, send the corrected mapping with `PUT /api/mapping`.
   - `findings`: data-quality checks (missing values, constant columns, sentinels such as
     -999, rare class, high correlation). Tell the user about each one. Record that it was
     seen with `POST /api/warnings/ack {"key": rule, "about": "<columns joined by ,>",
     "step": "load", "revision": "auto"}`; acknowledgements go into the report.
   - `analysis_allowed: false` means a blocking problem; fix the file or mapping first.
   - Missing/infinite/sentinel handling per feature: `PUT /api/handling`.
2. **Profile** — `GET /api/profile` (class balance, per-feature stats with AUC and KS),
   `GET /api/profile/correlation`, `GET /api/profile/feature/{name}`.
3. **Single feature** — `GET /api/ranking` (features by direction-corrected AUC with CI,
   pAUC, KS), `POST /api/roc {"feature"}`, `POST /api/distribution`. Choose an operating
   point with `POST /api/threshold {"feature", "criterion", "params", "commit"}` (try
   with `commit: false`, then commit) or a band with `POST /api/band {"feature", "mode":
   "inside"|"outside", "a", "b", "commit"}`. Set the session's target false-alarm rate and
   deployment prevalence with `PUT /api/settings`. Explain any metric on the user's data
   with `GET /api/explain/{metric}?target=feature:<name>`.
4. **Split** — `POST /api/split {"mode": "stratified"|"random"|"grouped",
   "proportions": [60, 20, 20], "preview": true}` shows the parts and checks; repeat with
   `"confirm": true, "revision": "auto"`. Grouped needs a column mapped as `group`. If
   `blocks_fit` is true, read `checks` and fix it.
5. **Uncertainty** — `POST /api/uncertainty {"target": {"feature"}}` (B = 200;
   `"refine": true` runs B = 2,000 as a task): CIs for every metric, ROC band, threshold
   stability.
6. **Combine** — needs a confirmed split. `POST /api/selection/l1` and
   `/api/selection/stepwise` suggest feature sets; `POST /api/model/fit {"family",
   "features", "settings"}` with family `logistic` (`C`, omitted = tuned on Validation),
   `lda`, `tree` (`depth`, `min_leaf`), `rules` (`{"rule": "<from rule search>"}`);
   `POST /api/rule-search {"features"}` searches two-feature rules. `GET /api/models`
   compares every model with the best single feature on Validation (`comparison.verdict`).
   Diagnose with `GET /api/errors`, `GET /api/slices`, `GET /api/two-feature`,
   `GET /api/model/{id}/rounding`.
7. **Test, once** — `POST /api/model/evaluate {"config_name", "target": {"model": id}
   or {"feature": name}, "revision": "auto"}`. This opens the held-out Test set and is
   logged permanently (`GET /api/test-log`).
8. **Report and export** — the report needs a committed single-feature operating point
   (409 `no_operating_point` otherwise), even when the recommendation is a model: commit
   one on the best feature in step 3 (or before exporting) and say in the report notes
   that it is the baseline. The sections summary, data, split, operating_point, test_log
   and reproducibility are always included. `POST /api/report {"format": "html"|"json"|"pdf",
   "sections"?, "notes"?, "author"?}` (in Python: `ecw.download_report("pdf",
   "out/report.pdf")`), and the deployable classifier with
   `GET /api/model/{id}/export?format=json|python`. Save these files for the user.

Session housekeeping: `GET /api/session`, `POST /api/session/undo` / `redo`,
`POST /api/session/save`, `GET /api/sessions`, `POST /api/sessions/{id}/open`,
`PUT /api/seed` (every split and resample uses the session seed, so results reproduce).

## Methodology guardrails (why ECW exists)

ECW is used to defend a decision with numbers. Don't undermine that from code:

- **The Test set is opened once, at the end, for the chosen configuration.** Compare
  options on Validation (`/api/models`, `/api/errors?part=validation`). A second
  evaluate answers with `warning` and `evaluation_count > 1`; that is logged in the
  report as a bias. Never evaluate several candidates on Test to pick the best one; if
  the user asks for that, explain why and offer the Validation comparison.
- **Before a split, numbers are in-sample** ("all data"). Say so when you report them,
  and recommend confirming a split before choosing a final threshold.
- **Pass on every warning** an answer carries (`warnings`, `findings`, `warning`,
  `badge`, `feasible: false` with `nearest_achievable`). Don't silently drop them.
- **Report numbers with their intervals** (`auc_ci`, `ci`), the part they come from,
  and n. A difference whose CIs overlap is not a demonstrated improvement.
- **Don't change the seed to shop for a better result.** Change it only when the user
  asks, and say that it changes the split.
- Undefined numbers are `null` with a reason in the JSON report; report them as
  undefined, not as zero.

## Reporting back

Lead with the decision and its numbers, e.g. "lead_decel_mps2 ≥ 4.79 catches 58.9% of
true events at a 1.0% false-alarm rate (all data, n = 7,996, before any split); AUC 0.961 [0.956, 0.966]".
Then the caveats ECW raised, then where the files are (report, classifier JSON, Python
snippet). Use ECW's own sentences (`sentence`, `verdict`, `your_data`) where they fit:
they are worded for non-statisticians.

## Practice data

`GET /api/synthetic` lists D01–D13, D16–D18 with what each demonstrates. Their analytic
truth is in `ecw/synth/data/<id>.truth.json` — useful to check a workflow before running it
on the user's data. `uv run ecw synth D17 --out data` writes one as a CSV.
