"""M3-T07: metric catalog metrics.yaml (REQ-6-01, REQ-6.1-01, REQ-6.3-01..17)."""

from __future__ import annotations

import numpy as np
import pytest

from ecw.core.catalog import FIELDS, evaluate, load_catalog
from ecw.core.metrics import compute

# Spec §6.3, transcribed: (catalog keys, formula, plain meaning, pitfall). "—" = no pitfall.
SPEC_TABLE = [
    (
        ["tpr"],
        "TP / P",
        "Share of true events the rule catches",
        "High TPR alone says nothing about false alarms",
    ),
    (["fnr"], "FN / P = 1 − TPR", "Share of true events missed", "—"),
    (
        ["tnr"],
        "TN / N",
        "Share of false events correctly rejected",
        "99% sounds good but means 10 false alarms per 1,000 false events",
    ),
    (
        ["fpr"],
        "FP / N = 1 − TNR",
        "Share of false events wrongly flagged",
        'Not the same as "share of alarms that are wrong" (that is 1 − precision)',
    ),
    (
        ["precision"],
        "TP / (TP + FP)",
        "When the rule says true, how often it is right",
        "Depends on prevalence; changes if the true/false mix changes",
    ),
    (
        ["npv"],
        "TN / (TN + FN)",
        "When the rule says false, how often it is right",
        "Depends on prevalence",
    ),
    (
        ["accuracy"],
        "(TP + TN) / (P + N)",
        "Share of all events classified correctly",
        'Misleading with imbalance: 99% by always saying "false" when 1% are true',
    ),
    (["balanced_accuracy"], "(TPR + TNR) / 2", "Accuracy with both classes weighted equally", "—"),
    (
        ["f1", "fbeta"],
        "(1 + β²)·P·R / (β²·P + R)",
        "One number combining precision and recall; β > 1 favors recall",
        "Ignores TN entirely",
    ),
    (
        ["mcc"],
        "(TP·TN − FP·FN) / √((TP+FP)(TP+FN)(TN+FP)(TN+FN))",
        "Correlation between rule and truth, −1 to 1",
        "Hard to interpret in event counts",
    ),
    (
        ["youden_j"],
        "TPR − FPR",
        "How far the point is above the chance line",
        "Assumes both errors cost the same",
    ),
    (
        ["auc"],
        "Area under TPR vs FPR",
        "Probability that a random true event scores higher than a random false event",
        "Includes FPR regions you would never operate in",
    ),
    (
        ["partial_auc"],
        "Area under ROC for FPR ≤ α",
        "Quality in the low-false-alarm region only",
        "Raw values are small; use the standardized form to compare",
    ),
    (
        ["average_precision"],
        "Σ (Rₙ − Rₙ₋₁)·Pₙ",
        "Area under the PR curve",
        "Baseline equals prevalence, not 0.5",
    ),
    (
        ["ks"],
        "max over t of |F₊(t) − F₋(t)|",
        "Largest gap between the two classes' cumulative distributions",
        "One point, ignores the rest of the curve",
    ),
    (
        ["prevalence"],
        "P / (P + N)",
        "Share of true events in the data",
        "Data prevalence may differ from deployment",
    ),
    (
        ["log_loss", "brier"],
        "standard definitions",
        "How good the model's probabilities are (models only)",
        "Only meaningful for probabilistic models",
    ),
]


def test_catalog_has_every_spec_row() -> None:
    cat = load_catalog()
    keys = [k for row in SPEC_TABLE for k in row[0]]
    assert sorted(cat) == sorted(keys)
    assert len(SPEC_TABLE) == 17


@pytest.mark.parametrize("row", SPEC_TABLE, ids=lambda r: r[0][0])
def test_texts_equal_spec(row: tuple[list[str], str, str, str]) -> None:
    keys, formula, meaning, pitfall = row
    for key in keys:
        e = load_catalog()[key]
        assert e["formula"] == formula
        assert e["meaning"] == meaning
        assert e["pitfall"] == ("" if pitfall == "—" else pitfall)


def test_six_fields_in_order() -> None:
    assert FIELDS == ("name", "meaning", "formula", "your_data", "when_it_matters", "pitfall")
    for key, entry in load_catalog().items():
        present = [f for f in entry if f in FIELDS]
        assert present == list(FIELDS), key
        assert entry["name"] and entry["when_it_matters"] and entry["your_data"], key
        assert isinstance(entry.get("aliases", []), list)


def test_meaning_has_no_math_symbols() -> None:
    for key, entry in load_catalog().items():
        assert not set(entry["meaning"]) & set("/=≥≤Σ√"), key


def test_aliases_for_tpr() -> None:
    assert load_catalog()["tpr"]["aliases"] == ["sensitivity", "recall", "hit rate"]


def test_catalog_matches_compute() -> None:
    cat = load_catalog()
    count_keys = {k for k, e in cat.items() if "expr" in e}
    assert count_keys == set(compute(1, 1, 1, 1))
    rng = np.random.default_rng(0)
    for _ in range(100):
        tp, fp, fn, tn = (int(v) for v in rng.integers(1, 50, 4))
        m = compute(tp, fp, fn, tn, beta=2.0)
        for key in count_keys:
            got = evaluate(cat[key]["expr"], tp=tp, fp=fp, fn=fn, tn=tn, beta=2.0)
            assert abs(got - m[key]) <= 1e-12, key


@pytest.mark.parametrize(
    "bad", ["__import__('os')", "TP.real", "[1][0]", "open('x')", "TP if 1 else 2"]
)
def test_evaluate_rejects_anything_but_arithmetic(bad: str) -> None:
    with pytest.raises(ValueError):
        evaluate(bad, tp=1, fp=1, fn=1, tn=1)
