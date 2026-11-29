# ECW developer guide

How the code is laid out, how to run and test it, and three worked extensions: a
threshold criterion, a metric and a model family. The examples marked
`<!-- example: ... -->` are extracted and executed by `tests/unit/test_dev_guide_examples.py`,
so they cannot drift from the code.

## Layout

| Path | What lives there |
| --- | --- |
| `ecw/core/` | The engine: reading files, validation, ROC and criteria, bootstrap, splits, models, export. No web code (an import test enforces it). |
| `ecw/core/data/metrics.yaml` | The metric catalog: every metric's name, meaning, formula and explanation. The single source for the UI, the report and the user guide. |
| `ecw/api/` | The FastAPI server: sessions, undo, tasks, routes. Binds to 127.0.0.1 only. |
| `ecw/report/` | HTML, PDF and JSON reports. |
| `ecw/tutorials/` | Walkthrough tutorials (YAML) and their state checks. |
| `ecw/synth/` | Synthetic datasets with analytical ground truth. |
| `frontend/` | The React app, built into `ecw/api/static/`. |
| `tests/` | `unit`, `property`, `reference`, `statistical`, `api`, `report`, `e2e`, `perf`, `security`. |
| `docs/` | Spec, plan, traceability, decisions, progress, user guide, this guide. |

## Running and testing

```
uv sync                      # Python dependencies (uv, Python 3.11+)
npm --prefix frontend ci     # frontend dependencies
uv run nox -s frontend       # lint, test and build the frontend
uv run ecw serve             # http://127.0.0.1:8765
uv run nox -s fast           # unit, property, reference, API and security tests
uv run nox -s e2e            # Playwright end-to-end tests
uv run nox -s statistical perf nightly   # slower levels (CI runs them nightly)
```

Rules the tests hold you to: every random draw takes an explicit seed; the engine is never
mocked; expected values come from outside the code under test (reference libraries,
analytical truth, or the definition written out); tolerances are calibrated and recorded
in `docs/DECISIONS.md`, never loosened to get a test green.

## Adding a threshold criterion

A criterion is one function from the confusion counts at every candidate threshold to a
score and a mask of feasible thresholds. Register it with `@register`; `choose` then picks
the best feasible threshold, ties broken the same way for every criterion.

<!-- example: criterion -->
```python
import numpy as np

from ecw.core.criteria import ConfusionPoints, register
from ecw.core.metrics import compute


@register("max_markedness", maximize=True)
def max_markedness(p: ConfusionPoints, params: dict) -> tuple[np.ndarray, np.ndarray]:
    """Markedness = precision + NPV - 1: how much a call (true or false) is worth."""
    m = compute(p.tp, p.fp, p.P - p.tp, p.N - p.fp)
    score = np.asarray(m["precision"] + m["npv"] - 1.0, dtype=np.float64)
    feasible = np.isfinite(score)  # undefined where nothing (or everything) is called true
    return np.where(feasible, score, -np.inf), feasible
```

To offer it in the app as well:
1. Add it to `CRITERIA` in `frontend/src/screens/single/CriterionPicker.tsx` (label and
   parameters); add it to `GUIDED` only if a beginner should see it.
2. If it has parameters, validate them in `ecw/api/routes/single.py` like the others.
3. Add a reference test (expected values from the definition, not from `choose`) under
   `tests/unit/criteria/`, and a row in `docs/TRACEABILITY.md`.

## Adding a metric

A metric lives in two places that a test keeps in step: the catalog entry (the six
explanation fields, plus `expr`, the arithmetic in TP, FP, TN, FN, P and N) and
`ecw.core.metrics.compute`.

<!-- example: metric-yaml -->
```yaml
markedness:
  name: Markedness
  aliases: [deltaP]
  meaning: How much a call of either kind tells you beyond chance
  formula: Precision + NPV − 1
  your_data: "{value} at this threshold"
  when_it_matters: Use it when both kinds of call are acted on.
  pitfall: Undefined when no event, or every event, is called true
  expr: TP / (TP + FP) + TN / (TN + FN) - 1
```

<!-- example: metric-compute -->
```python
def markedness(out: dict) -> object:
    """The line added to compute(), after precision and npv: out["markedness"] = ..."""
    return out["precision"] + out["npv"] - 1.0
```

Then:
1. Add the entry to `ecw/core/data/metrics.yaml` and the line to `compute()`;
   `tests/unit/test_catalog.py::test_catalog_matches_compute` checks that the two agree.
2. If the metric should appear as a card, add its key to `CARD_KEYS` in
   `ecw/api/routes/single.py`.
3. Run `uv run ecw docs` to regenerate `docs/USER_GUIDE.md`.

## Adding a model family

A linear family maps the preprocessed (standardized, imputed) Train features to
coefficients and an intercept. `fit_and_freeze` converts the result to the original
units, chooses its threshold on Validation and freezes it, so a new family scores,
rounds and exports like the built-in ones.

<!-- example: family -->
```python
import numpy as np

from ecw.core.models import LinearFit
from ecw.core.models.fitted import register_family


@register_family("centroid")
def centroid(Z: np.ndarray, y: np.ndarray, settings: dict, seed: int) -> LinearFit:
    """Score along the line between the two class means (in standardized units)."""
    direction = Z[y == 1].mean(axis=0) - Z[y == 0].mean(axis=0)
    return LinearFit("centroid", direction, 0.0, dict(settings))
```

To offer it in the app as well:
1. Add its name to `FAMILIES` in `ecw/api/routes/models.py`.
2. Add it to the family list in `frontend/src/screens/combine/setup.tsx`.
3. Add a reference test against an independent implementation (for example a library
   that fits the same model) under `tests/reference/`.
