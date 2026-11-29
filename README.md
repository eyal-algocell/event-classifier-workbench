# ECW — Event Classifier Workbench

ECW helps an engineer find the threshold, band or small model that best separates true
from false events in a table of measurements, and defend that choice: ROC and
precision–recall curves, criteria for choosing a threshold, honest Train / Validation /
Test evaluation, uncertainty from the bootstrap, and a report in HTML, PDF and JSON.

**Your data never leaves the computer.** ECW runs a local server bound to 127.0.0.1 only,
loads no CDN assets, sends no telemetry and makes no outbound requests; tests enforce this.

## Install

From a release wheel (Python 3.11 or later):

```
python -m venv .venv
.venv/bin/pip install ecw-<version>-py3-none-any.whl     # Windows: .venv\Scripts\pip
ecw --version
```

From a checkout, with [uv](https://docs.astral.sh/uv/):

```
uv sync
npm --prefix frontend ci && uv run nox -s frontend   # builds the web app into ecw/api/static
```

The PDF report uses Playwright's Chromium; install it once with
`uv run playwright install chromium` (or `python -m playwright install chromium`).

## Run

```
ecw serve                 # opens http://127.0.0.1:8765 in your browser
ecw serve --no-browser    # start the server only
ecw synth D17 --out data  # write a synthetic practice dataset
ecw docs                  # regenerate docs/USER_GUIDE.md
```

On the first launch ECW offers a walkthrough on practice data (about 45 minutes for the
core path); it can be resumed from Home at any time.

## Test

```
uv run nox -s lint types fast   # every commit
uv run nox -s frontend e2e      # the web app and end-to-end tests
uv run nox -s statistical perf nightly   # slower levels, run nightly in CI
```

## Documentation

- [User guide](docs/USER_GUIDE.md): the walkthrough and every metric, generated from the
  catalog and the tutorials.
- [Developer guide](docs/DEVELOPER_GUIDE.md): layout, testing rules, and how to add a
  criterion, a metric or a model family.
- [Specification](docs/SPEC.md), [plan](docs/PLAN.md),
  [traceability](docs/TRACEABILITY.md), [decisions](docs/DECISIONS.md),
  [progress](docs/PROGRESS.md).
