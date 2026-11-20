"""M6-T17: JSON export (REQ-8.5-04, REQ-11.1-03 definition half)."""

from __future__ import annotations

import json
import math

import jsonschema
import numpy as np
import pytest

from ecw.core.criteria import CriterionSpec
from ecw.core.export import (
    EXPORTERS,
    SCHEMA,
    available_formats,
    export_definition,
    load_definition,
    register_exporter,
)
from ecw.core.models.fitted import fit_and_freeze
from ecw.core.models.tree import fit_tree_rules
from ecw.core.rules import BandRule, ThresholdRule
from tests.unit.models.helpers import train_mask, xy

X, Y, NAMES = xy("D06")
TR = train_mask(len(Y), 0.6, seed=6)


def models():  # type: ignore[no-untyped-def]
    lin = fit_and_freeze(
        "logistic",
        X[TR],
        Y[TR],
        X[~TR],
        Y[~TR],
        NAMES,
        CriterionSpec("youden"),
        seed=1,
        pre_opts={"pairs": "all", "transforms": {"f1": ("signed_sqrt", {})}},
    ).model
    X9, y9, n9 = xy("D09")
    rules = fit_tree_rules(X9, y9, n9, depth=2, seed=0).rules
    return [
        ("linear", lin, NAMES),
        ("rules", rules, n9),
        ("threshold", ThresholdRule("upper", 0.5), ["f1"]),
        ("band", BandRule("inside", -1.0, 1.0), ["f1"]),
    ]


@pytest.mark.parametrize("i", range(4))
def test_schema_and_fields(i: int) -> None:
    kind, model, names = models()[i]
    d = export_definition(
        model,
        features=names,
        criterion={"name": "youden", "params": {}},
        split_version=2,
        seed=7,
        data_sha256="ab" * 32,
        validation_metrics={"tpr": {"value": 0.8, "ci": [0.7, 0.9]}},
    )
    jsonschema.validate(d, SCHEMA)
    assert d["kind"] == kind and d["schema_version"] == 1
    for key in (
        "features",
        "criterion",
        "split_version",
        "seed",
        "data_sha256",
        "validation_metrics",
        "missing_policy",
        "ecw_version",
    ):
        assert key in d, key
    text = json.dumps(d, allow_nan=False)
    assert "NaN" not in text and "Infinity" not in text


@pytest.mark.parametrize("i", range(4))
def test_load_reproduces_scores(i: int) -> None:
    kind, model, names = models()[i]
    d = json.loads(json.dumps(export_definition(model, features=names, seed=1)))
    back = load_definition(d)
    rows = (X if kind in ("linear", "threshold", "band") else xy("D09")[0])[:1000]
    cols = rows[:, : len(names)]
    if kind == "linear":
        assert np.array_equal(back.score(cols), model.score(cols))
    assert np.array_equal(back.predict(cols), model.predict(cols))


def test_floats_round_trip_exactly() -> None:
    d = export_definition(ThresholdRule("upper", 0.1 + 0.2), features=["f1"], seed=1)
    assert json.loads(json.dumps(d))["model"]["threshold"] == 0.1 + 0.2


def test_infinite_threshold_is_encoded() -> None:
    d = export_definition(ThresholdRule("upper", math.inf), features=["f1"], seed=1)
    json.dumps(d, allow_nan=False)
    assert load_definition(d).threshold == math.inf


def test_exporter_registry() -> None:
    @register_exporter("dummy")
    def dummy(definition: dict) -> str:  # type: ignore[type-arg]
        return "x"

    try:
        assert {"json", "python", "dummy"} <= set(available_formats())
    finally:
        EXPORTERS.pop("dummy")
