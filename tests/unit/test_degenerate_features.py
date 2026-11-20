"""M3-T22: profile AUC/KS, constant and degenerate features (REQ-4-14, E4, E5, review focus 1)."""

from __future__ import annotations

import numpy as np

from ecw.core.dataset import HandlingChoices, prepare
from ecw.core.mapping import Role
from ecw.core.metrics import ks
from ecw.core.profile import feature_table
from ecw.core.ranking import rank_features, with_separation
from ecw.core.roc import auc, confusion_curve
from ecw.core.validate import excluded_from_ranking, validate
from tests.unit.validate.helpers import table

RNG = np.random.default_rng(2)


def build(**cols: list[str]):  # type: ignore[no-untyped-def]
    labels = ["1", "0"] * 20
    t, m = table(labels, **cols)
    for c in cols:
        m = m.with_role(c, Role.FEATURE)
    return prepare(t, m, HandlingChoices()), excluded_from_ranking(validate(t, m))


def test_profile_has_auc_and_ks() -> None:
    x = [f"{v:.4f}" for v in RNG.normal(size=40)]
    ds, excl = build(x=x)
    rows = with_separation(feature_table(ds, excl), ds)
    v = ds.feature("x")
    c = confusion_curve(v.values, v.y, "upper")
    a = auc(c)
    assert rows[0]["auc"] == max(a, 1 - a) and rows[0]["ks"] == ks(c)


def test_e4_constant_feature() -> None:
    ds, excl = build(c=["5"] * 40, x=[f"{v:.3f}" for v in RNG.normal(size=40)])
    row = next(r for r in rank_features(ds, excluded=excl) if r["feature"] == "c")
    assert row["auc_corrected"] == 0.5 and row["excluded"] is True
    assert "c" in excl


def test_missing_for_a_whole_class_is_unavailable() -> None:
    z = ["" if i % 2 else f"{i}" for i in range(40)]  # only positives have values
    ds, excl = build(z=z, x=[f"{v:.3f}" for v in RNG.normal(size=40)])
    rows = {r["feature"]: r for r in rank_features(ds, excluded=excl)}
    assert rows["z"]["unavailable"] == "No values for false events after handling choices"
    assert rows["z"]["auc_corrected"] is None and rows["z"]["excluded"] is True


def test_all_missing_feature_is_unavailable() -> None:
    ds, excl = build(z=[""] * 40, x=[f"{v:.3f}" for v in RNG.normal(size=40)])
    rows = {r["feature"]: r for r in rank_features(ds, excluded=excl)}
    assert rows["z"]["unavailable"] == "No values after handling choices"
    assert list(rows)[-1] == "z"


def test_e5_perfect_separation() -> None:
    x = [str(i if i % 2 == 0 else 100 + i) for i in range(40)]  # labels alternate 1,0
    ds, excl = build(x=x)
    row = rank_features(ds, excluded=excl)[0]
    assert row["auc_corrected"] == 1.0
    assert 38 < row["youden_threshold"] < 101 or row["direction"] == "lower"
