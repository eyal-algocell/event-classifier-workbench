"""M1-T11: truth.json schema and writer (REQ-12.1-03)."""

from __future__ import annotations

import json
import math

import jsonschema
import numpy as np
import pytest

from ecw.synth import generate, registered_ids
from ecw.synth.truth import TRUTH_SCHEMA, dumps_truth, loads_truth

V1_IDS = [
    "D01",
    "D02",
    "D03",
    "D04",
    "D05",
    "D06",
    "D07",
    "D08",
    "D09",
    "D10",
    "D11",
    "D12",
    "D13",
    "D16",
    "D17",
    "D18",
]


def test_all_v1_datasets_registered() -> None:
    assert registered_ids() == V1_IDS


@pytest.mark.parametrize("dataset_id", V1_IDS)
def test_truth_validates(dataset_id: str) -> None:
    truth = loads_truth(dumps_truth(generate(dataset_id).truth))
    jsonschema.validate(truth, TRUTH_SCHEMA)
    for key in (
        "id",
        "name",
        "seed",
        "n",
        "prevalence",
        "params",
        "features",
        "expected",
        "tolerances",
    ):
        assert key in truth
    assert truth["tolerances"] == {}  # generated truth has none; calibration adds them


@pytest.mark.parametrize("dataset_id", V1_IDS)
def test_round_trip_is_lossless(dataset_id: str) -> None:
    truth = generate(dataset_id).truth
    text = dumps_truth(truth)
    assert dumps_truth(loads_truth(text)) == text
    assert "NaN" not in text and "Infinity" not in text


def test_numpy_values_are_converted() -> None:
    text = dumps_truth({"a": np.float64(0.25), "b": np.int64(3), "c": np.array([1.0, 2.0])})
    assert json.loads(text) == {"a": 0.25, "b": 3, "c": [1.0, 2.0]}


def test_non_finite_values_are_rejected() -> None:
    with pytest.raises(ValueError, match="non-finite"):
        dumps_truth({"x": math.inf})
    with pytest.raises(ValueError, match="non-finite"):
        dumps_truth({"x": [np.nan]})


def test_schema_rejects_missing_expected() -> None:
    truth = loads_truth(dumps_truth(generate("D01").truth))
    del truth["expected"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(truth, TRUTH_SCHEMA)


def test_shipped_calibrated_tolerances_validate() -> None:
    from pathlib import Path

    from ecw.synth.truth import read_truth

    data = Path(__file__).resolve().parents[3] / "ecw" / "synth" / "data"
    for name in ("D02", "D04", "D06", "D07"):
        truth = read_truth(data / f"{name}.truth.json")
        jsonschema.validate(truth, TRUTH_SCHEMA)
        assert truth["tolerances"], name
