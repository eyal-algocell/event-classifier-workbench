"""M3-T20: feature ranking (REQ-5.5-01 engine half, REQ-5.1-07)."""

from __future__ import annotations

import numpy as np
import pytest

from ecw.core.criteria import ConfusionPoints, CriterionSpec, choose
from ecw.core.dataset import HandlingChoices, prepare
from ecw.core.io import read_table
from ecw.core.mapping import infer_mapping
from ecw.core.ranking import rank_features
from ecw.core.roc import auc, confusion_curve, partial_auc
from ecw.core.validate import excluded_from_ranking, validate
from tests.helpers.datasets import DATA


def dataset(dataset_id: str):  # type: ignore[no-untyped-def]
    t = read_table(DATA / f"{dataset_id}.csv")
    m = infer_mapping(t)
    return prepare(t, m, HandlingChoices()), excluded_from_ranking(validate(t, m))


def test_d02_order() -> None:
    ds, excluded = dataset("D02")
    rows = rank_features(ds, excluded=excluded)
    informative = [r["feature"] for r in rows if r["feature"] != "f_d00"]
    assert informative == ["f_d30", "f_d20", "f_d15", "f_d10", "f_d05"]
    assert all(r["auc_label"] == "direction-corrected" for r in rows)


def test_row_fields() -> None:
    ds, excluded = dataset("D02")
    row = next(r for r in rank_features(ds, excluded=excluded) if r["feature"] == "f_d15")
    for key in (
        "feature",
        "direction",
        "auc_corrected",
        "pauc",
        "ks",
        "tpr_at_target_fpr",
        "target_fpr_used",
        "youden_j",
        "youden_threshold",
        "missing_pct",
        "sparkline",
        "excluded",
        "unavailable",
    ):
        assert key in row, key
    v = ds.feature("f_d15")
    c = confusion_curve(v.values, v.y, "upper")
    assert row["auc_corrected"] == pytest.approx(auc(c), abs=1e-15)
    assert row["pauc"]["standardized"] == pytest.approx(partial_auc(c, 0.1).standardized)
    youden = choose(ConfusionPoints.from_curve(c), CriterionSpec("youden"))
    assert row["youden_j"] == pytest.approx(youden.value)
    assert row["youden_threshold"] == c.thresholds[youden.index]
    target = choose(ConfusionPoints.from_curve(c), CriterionSpec("target_fpr", {"alpha": 0.1}))
    assert row["tpr_at_target_fpr"] == pytest.approx(c.tpr[target.index])
    assert row["target_fpr_used"] == 0.1
    spark = row["sparkline"]
    assert len(spark["edges"]) == 21 and len(spark["pos"]) == len(spark["neg"]) == 20


def test_target_fpr_setting_is_used() -> None:
    ds, excluded = dataset("D02")
    row = rank_features(ds, excluded=excluded, target_fpr=0.01)[0]
    assert row["target_fpr_used"] == 0.01


def test_lower_direction_feature() -> None:
    ds, excluded = dataset("D03")
    row = rank_features(ds, excluded=excluded)[0]
    assert row["direction"] == "lower" and row["auc_corrected"] > 0.8


def test_excluded_features_sort_last() -> None:
    ds, excluded = dataset("D13")
    rows = rank_features(ds, excluded=excluded)
    assert rows[-1]["feature"] == "calib_const" and rows[-1]["excluded"] is True
    assert np.all(np.diff([r["auc_corrected"] for r in rows[:-1]]) <= 0)
