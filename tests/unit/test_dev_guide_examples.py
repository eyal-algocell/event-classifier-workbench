"""M12-T09: the developer guide's worked examples run (REQ-15-15, developer guide).

Each example is extracted from docs/DEVELOPER_GUIDE.md (the code block after its
`<!-- example: name -->` marker) and executed. Expected values are computed here from
the definitions, not taken from the code the example extends.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml

from ecw.core.catalog import FIELDS, evaluate
from ecw.core.criteria import CRITERIA, ConfusionPoints, CriterionSpec, choose
from ecw.core.export import export_definition
from ecw.core.metrics import compute
from ecw.core.models.fitted import LINEAR_FAMILIES, fit_and_freeze
from ecw.core.roc import auc, confusion_curve
from tests.unit.models.helpers import xy

GUIDE = Path(__file__).resolve().parents[2] / "docs" / "DEVELOPER_GUIDE.md"


def example(name: str) -> str:
    text = GUIDE.read_text(encoding="utf-8")
    m = re.search(rf"<!-- example: {name} -->\s*```\w*\n(.*?)```", text, re.S)
    assert m is not None, f"no example {name!r} in the guide"
    return m.group(1)


def run(name: str) -> dict[str, Any]:
    scope: dict[str, Any] = {}
    exec(compile(example(name), f"DEVELOPER_GUIDE:{name}", "exec"), scope)  # noqa: S102
    return scope


@pytest.fixture()
def cleanup() -> Iterator[None]:
    yield
    CRITERIA.pop("max_markedness", None)
    LINEAR_FAMILIES.pop("centroid", None)


def test_example_criterion_registers_and_is_chosen(cleanup: None) -> None:
    run("criterion")
    assert "max_markedness" in CRITERIA
    rng = np.random.default_rng(7)
    y = rng.integers(0, 2, 400).astype(np.int8)
    x = rng.normal(size=400) + y
    curve = confusion_curve(x, y, "upper")
    points = ConfusionPoints.from_curve(curve)
    got = choose(points, CriterionSpec("max_markedness")).index
    # the definition, threshold by threshold
    best, best_i = -np.inf, -1
    for i in range(len(points.tp)):
        tp, fp = float(points.tp[i]), float(points.fp[i])
        fn, tn = points.P - tp, points.N - fp
        if tp + fp == 0 or tn + fn == 0:
            continue
        v = tp / (tp + fp) + tn / (tn + fn) - 1
        if v > best:
            best, best_i = v, i
    tp, fp = float(points.tp[got]), float(points.fp[got])
    chosen = tp / (tp + fp) + (points.N - fp) / (points.N - fp + points.P - tp) - 1
    assert best_i >= 0
    assert chosen == pytest.approx(best, abs=1e-12)  # the chosen threshold is a best one


def test_example_metric_fits_the_catalog() -> None:
    entry = yaml.safe_load(example("metric-yaml"))["markedness"]
    assert list(k for k in entry if k in FIELDS) == list(FIELDS)  # six fields, in order
    line = run("metric-compute")["markedness"]
    rng = np.random.default_rng(3)
    for _ in range(100):
        tp, fp, fn, tn = (int(v) for v in rng.integers(1, 50, 4))
        want = tp / (tp + fp) + tn / (tn + fn) - 1  # the definition
        assert evaluate(entry["expr"], tp=tp, fp=fp, fn=fn, tn=tn) == pytest.approx(want, abs=1e-12)
        assert line(compute(tp, fp, fn, tn)) == pytest.approx(want, abs=1e-12)


def test_example_family_fits_and_exports(cleanup: None) -> None:
    run("family")
    assert "centroid" in LINEAR_FAMILIES
    X, y, names = xy("D06", n=3000)
    rng = np.random.default_rng(11)
    order = rng.permutation(len(y))
    tr, va = order[:1800], order[1800:2400]
    fm = fit_and_freeze("centroid", X[tr], y[tr], X[va], y[va], names, CriterionSpec("youden"),
                        seed=11)  # fmt: skip
    assert fm.family == "centroid" and np.isfinite(fm.model.threshold)
    d = export_definition(fm.model, features=names)
    assert d["kind"] == "linear" and len(d["model"]["terms"]) == len(names)
    # D06's three features each carry signal: the combined score must separate well
    s = fm.model.score(X[va])
    assert auc(confusion_curve(s, y[va], "upper")) > 0.8
