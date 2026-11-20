"""M3-T06: metric functions (REQ-6.2-01, REQ-6.3-01..12, 15, 16)."""

from __future__ import annotations

import math
import warnings
from fractions import Fraction as F

import numpy as np
import pytest

from ecw.core.metrics import compute

TP, FN, FP, TN = 91, 9, 23, 977  # the spec's example sentence (§5.4)


def test_spec_example() -> None:
    m = compute(TP, FP, FN, TN, beta=2.0)
    P, N = TP + FN, FP + TN
    prec, rec = F(TP, TP + FP), F(TP, P)
    expected = {
        "tpr": F(TP, P),
        "fnr": F(FN, P),
        "tnr": F(TN, N),
        "fpr": F(FP, N),
        "precision": prec,
        "npv": F(TN, TN + FN),
        "accuracy": F(TP + TN, P + N),
        "balanced_accuracy": (F(TP, P) + F(TN, N)) / 2,
        "f1": 2 * prec * rec / (prec + rec),
        "fbeta": (1 + 4) * prec * rec / (4 * prec + rec),
        "youden_j": F(TP, P) - F(FP, N),
        "prevalence": F(P, P + N),
    }
    for key, value in expected.items():
        assert m[key] == pytest.approx(float(value), abs=1e-15), key
    mcc = (TP * TN - FP * FN) / math.sqrt((TP + FP) * (TP + FN) * (TN + FP) * (TN + FN))
    assert m["mcc"] == pytest.approx(mcc, abs=1e-15)
    assert m["tpr"] == 0.91 and m["fpr"] == 0.023


@pytest.mark.parametrize(
    ("counts", "undefined"),
    [
        ((0, 0, 5, 5), {"precision", "mcc"}),  # nothing called positive
        ((5, 5, 0, 0), {"npv", "mcc"}),  # nothing called negative
        ((5, 0, 0, 5), set()),
    ],
)
def test_undefined_is_nan_without_warnings(counts: tuple[int, ...], undefined: set[str]) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        m = compute(*counts)
    for key in undefined:
        assert math.isnan(m[key]), key
    for key in set(m) - undefined:
        assert not math.isnan(m[key]), key


def test_vectorized_over_arrays() -> None:
    tp = np.array([0, 1, 2])
    fp = np.array([0, 1, 1])
    fn = 2 - tp
    tn = 2 - fp
    m = compute(tp, fp, fn, tn)
    assert m["tpr"].tolist() == [0.0, 0.5, 1.0]
    assert math.isnan(m["precision"][0]) and m["precision"][2] == pytest.approx(2 / 3)


def test_keys() -> None:
    assert set(compute(1, 1, 1, 1)) == {
        "tpr",
        "fnr",
        "tnr",
        "fpr",
        "precision",
        "npv",
        "accuracy",
        "balanced_accuracy",
        "f1",
        "fbeta",
        "mcc",
        "youden_j",
        "prevalence",
    }
