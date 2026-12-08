# ECW — Event Classifier Workbench

[![CI](https://github.com/eyal-algocell/event-classifier-workbench/actions/workflows/merge.yml/badge.svg)](https://github.com/eyal-algocell/event-classifier-workbench/actions/workflows/merge.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)

ECW helps you find the threshold, band or small model that best separates **true** from
**false** events in a table of measurements, and then defend that choice. You give it a
CSV or Excel file with one row per event, a label column and numeric feature columns. ECW
then gives you:

- the features ranked by how well each one separates the classes (AUC with confidence intervals, partial AUC, KS);
- ROC and precision–recall curves, and a threshold you choose by a stated criterion, e.g. "false-alarm rate at most 1%", "balanced (Youden J)", or a band you place by hand;
- an honest Train / Validation / Test split, where Test is opened once, at the end, and every opening is logged;
- bootstrap uncertainty: confidence intervals for every metric, and how stable the threshold is;
- small combined models (logistic regression, LDA, a shallow decision tree, a two-feature rule search) compared fairly with the best single feature;
- a report in HTML, PDF and JSON, plus a deployable JSON definition of the classifier and a Python snippet that evaluates it.

**Your data never leaves your computer.** ECW is a local web app:
- the server binds to 127.0.0.1 only;
- the interface loads nothing from the internet;
- there is no telemetry and there are no outbound requests.

Automated tests enforce all of this.

![The single-feature screen: ranking, distribution, ROC and PR curves, confusion matrix, metrics with intervals, threshold stability](docs/images/single-feature.png)

## Quick start (from source, about 5 minutes)

You need:

| Tool | Version | Get it |
| --- | --- | --- |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | any recent | manages Python and the dependencies; it downloads Python 3.11+ if you don't have it |
| [Node.js](https://nodejs.org/) | 20.11 or later | builds the web interface (needed once) |
| git | any | to clone |

Then, on Linux, macOS or Windows (PowerShell or a POSIX shell):

```
git clone https://github.com/eyal-algocell/event-classifier-workbench.git
cd event-classifier-workbench
uv sync                                    # Python dependencies into .venv
npm --prefix frontend ci                   # web-interface dependencies
npm --prefix frontend run build            # builds the interface into ecw/api/static
uv run playwright install chromium         # the PDF report's renderer (once)
uv run ecw serve                           # opens http://127.0.0.1:8765
```

On the first launch ECW offers a **walkthrough** on built-in practice data, about 45
minutes for the core path. Take it: it shows each screen on real numbers, and you can
pause and resume it from Home.

To try ECW on a practice file without the walkthrough, choose **Home → Try a synthetic
dataset → D17**, or write the file to disk and load it like your own:

```
uv run ecw synth D17 --out data            # data/D17.csv and its truth file
```

## Using it on your own data

Prepare a `.csv`, `.tsv`, `.xlsx` or `.xls` file:
- one header row and one event per row;
- **one label column** with exactly two values, e.g. `1`/`0`, `true`/`false`, `yes`/`no`;
- one or more **numeric feature columns**;
- optionally, a group ID column (e.g. a drive or clip ID), so related events stay on the same side of the split.

Then:
1. **Load and map:** open the file from Home. ECW guesses each column's role, and you confirm. It also checks the file (missing values, constant columns, sentinel values like `-999`, a rare class, highly correlated features) and tells you what it found.
2. **Profile:** class balance and each feature's distribution.
3. **Single feature:** pick a feature and choose a threshold or band by a stated criterion. Every number has an ⓘ explaining what it means with your data.
4. **Split:** confirm Train / Validation / Test (stratified, random, or grouped by the group column).
5. **Combine:** fit a model or search two-feature rules, compared with the best single feature on Validation. Then evaluate your final choice on Test, once.
6. **Report:** export HTML, PDF or JSON, and the classifier definition.

Guided mode walks these steps in order and asks you to acknowledge each warning. Expert
mode (top bar) lets you move freely and shows more statistics. Sessions save
automatically under `~/.ecw/` (set `ECW_HOME` to move it). Undo and redo cover every
step.

The [user guide](docs/USER_GUIDE.md) has the full walkthrough and a page per metric.

![The report screen with the HTML report preview](docs/images/report.png)

## Using ECW from code or an AI coding agent

Everything the interface does is also available without a browser, through the same
local API, so a script or an AI coding agent (Claude Code, Antigravity) can run a whole
analysis. It still runs only on 127.0.0.1.

```
uv run ecw api POST /api/dataset/synthetic --json '{"id": "D17"}'
uv run ecw api GET /api/ranking
uv run ecw api POST /api/report --json '{"format": "pdf"}' --out out/report.pdf
```

```python
from ecw.agent import Client

with Client() as ecw:  # starts ECW in this process on a free 127.0.0.1 port
    ecw.post("/api/dataset/synthetic", json={"id": "D17"})
    best = ecw.get("/api/ranking")["rows"][0]["feature"]
    ecw.post(
        "/api/threshold",
        json={
            "feature": best,
            "criterion": "target_fpr",
            "params": {"alpha": 0.01},
            "commit": True,
            "revision": "auto",
        },
    )
    ecw.download_report("pdf", "out/report.pdf")
```

The repository ships two agent skills, in `.claude/skills/` for Claude Code and
`.agent/skills/` for Antigravity; open the repository in either tool and they load
automatically:
- **ecw-analysis**: the analysis workflow from code, with the methodology rules (Test
  opened once, warnings passed on, numbers quoted with intervals) and a reference for
  every API route;
- **ecw-develop**: changing ECW itself: testing rules, commands, how to extend it.

## Commands

```
uv run ecw serve                   # start and open the browser (127.0.0.1:8765)
uv run ecw serve --port 0          # pick a free port
uv run ecw serve --no-browser      # start the server only
uv run ecw synth D02 --out data    # practice datasets: D01–D13, D16, D17, D18
uv run ecw docs                    # regenerate docs/USER_GUIDE.md
uv run ecw api GET /api/session    # call the API from the terminal (see above)
uv run ecw --version
```

## Installing without a checkout

To give ECW to someone without Node or a clone, build a wheel once. It contains the
built interface:

```
uv build --wheel                   # after `npm --prefix frontend run build`; writes dist/ecw-<version>-py3-none-any.whl
```

The other person then installs it into any Python 3.11+ environment:

```
python -m venv .venv
.venv/bin/pip install ecw-<version>-py3-none-any.whl   # Windows: .venv\Scripts\pip install ...
.venv/bin/python -m playwright install chromium        # for PDF reports
.venv/bin/ecw serve
```

`pip install` fetches ECW's pinned dependencies from PyPI. For a machine with no internet
access, download them once on a connected machine of the same OS and Python version
(`pip download ecw-<version>-py3-none-any.whl -d wheelhouse`), copy the `wheelhouse`
folder over, and install with `pip install --no-index --find-links wheelhouse ecw`.
`playwright install chromium` also needs the internet once (copy its browser folder, or
use `ECW_PDF_RENDERER=weasyprint`). Once installed, ECW runs fully offline.

## Troubleshooting

| You see | Do this |
| --- | --- |
| "ECW is running, but the interface has not been built" | Run `npm --prefix frontend ci` and `npm --prefix frontend run build`, then restart `ecw serve`. |
| PDF export says the renderer is missing | `uv run playwright install chromium`. Or set `ECW_PDF_RENDERER=weasyprint` with WeasyPrint installed. |
| `address already in use` | Another program uses port 8765: `uv run ecw serve --port 0`. |
| `python` is not found, or is the wrong version | Use `uv run ...`; uv provides the right Python. |
| Windows: `uv sync` fails with "The system cannot find the path specified" | A dependency's file path is over Windows' 260-character limit. Clone into a short folder (e.g. `C:\src`), or [enable long paths](https://learn.microsoft.com/windows/win32/fileio/maximum-file-path-limitation#enable-long-paths-in-windows-10-version-1607-and-later). |

## Development

```
uv run nox -s lint types fast      # lint, type checks, unit/property/reference/API/security tests (minutes)
uv run nox -s frontend             # frontend lint, Vitest, production build
uv run nox -s report e2e           # report tests; Playwright end-to-end in Chromium and Firefox (about 45 min)
uv run nox -s statistical perf     # statistical calibration and performance budgets (slow; nightly in CI)
uv run nox -s security clean_install
```

For the end-to-end tests, also run `uv run playwright install chromium firefox`. Read
the [developer guide](docs/DEVELOPER_GUIDE.md) before changing code. It covers the
layout, the testing rules (explicit seeds, the engine is never mocked, expected values
come from outside the code under test, tolerances are never loosened), and worked
examples of adding a threshold criterion, a metric and a model family. Contributions
are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).

## Project status

Version 1 is feature-complete. Every automated level passes, from unit to end-to-end,
statistical, performance, security and clean install; see [progress](docs/PROGRESS.md).
Still open:
- the manual release checks: usability sessions, SUS score, browser smoke tests ([release checklist](docs/RELEASE_CHECKLIST.md));
- an intermittent test-suite hang seen only on Windows, recorded in [progress](docs/PROGRESS.md).

## Documentation

| Document | What it is |
| --- | --- |
| [User guide](docs/USER_GUIDE.md) | The walkthrough and every metric, generated from the metric catalog and the tutorials |
| [Developer guide](docs/DEVELOPER_GUIDE.md) | Code layout, testing rules, how to extend |
| [Specification](docs/SPEC.md) | What ECW must do, and why |
| [Spec notes](docs/SPEC_NOTES.md) and [decisions](docs/DECISIONS.md) | Rulings on ambiguous points, dependencies, calibrated tolerances |
| [Plan](docs/PLAN.md) and [traceability](docs/TRACEABILITY.md) | Milestones and tasks; every requirement mapped to its test |
| [Progress](docs/PROGRESS.md) | What each milestone built, its review, open issues and verification output |
| [Release checklist](docs/RELEASE_CHECKLIST.md) | The manual checks before a release |

## License

[MIT](LICENSE).
