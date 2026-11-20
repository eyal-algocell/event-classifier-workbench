"""M4-T11: ranking CIs, pairwise DeLong, AUC-CI warning (REQ-5.5-01, REQ-5.5-03, REQ-6.4-02)."""

from __future__ import annotations

import numpy as np

from ecw.core.ci import delong, delong_paired
from ecw.core.dataset import HandlingChoices, prepare
from ecw.core.io import read_table
from ecw.core.mapping import infer_mapping
from ecw.core.ranking import pairwise_delong, rank_features
from ecw.core.validate import excluded_from_ranking, validate
from ecw.core.warnings import auc_ci_wide
from tests.helpers.datasets import DATA


def ds(dataset_id: str):  # type: ignore[no-untyped-def]
    t = read_table(DATA / f"{dataset_id}.csv")
    m = infer_mapping(t)
    return prepare(t, m, HandlingChoices()), excluded_from_ranking(validate(t, m))


def test_rows_carry_delong_ci() -> None:
    d, excl = ds("D02")
    for row in rank_features(d, excluded=excl):
        v = d.feature(row["feature"])
        r = delong(v.values, v.y, row["direction"])
        assert row["auc_ci"] == r.ci()


def test_pairwise_delong_matrix() -> None:
    d, excl = ds("D17")
    rows = rank_features(d, excluded=excl)
    res = pairwise_delong(d, rows, top_k=5)
    names, p = res["features"], np.asarray(res["p"], dtype=float)
    assert names == [r["feature"] for r in rows[:5]]
    assert np.allclose(p, p.T, equal_nan=True) and np.isnan(np.diag(p)).all()
    a, b = names[0], names[1]
    X, y, _ = d.matrix([a, b])
    keep = ~np.isnan(X).any(axis=1)
    s = [X[keep, i] * (1 if rows[i]["direction"] == "upper" else -1) for i in (0, 1)]
    assert abs(p[0, 1] - delong_paired(y[keep], s[0], s[1]).p) < 1e-12


def test_auc_ci_wide_warning() -> None:
    assert auc_ci_wide((0.70, 0.81)) is not None
    assert auc_ci_wide((0.70, 0.80)) is None  # exactly 0.1: not wider than 0.1
    d16, e16 = ds("D16")
    assert rank_features(d16, excluded=e16)[0]["warnings"] == ["auc_ci_wide"]
    d02, e02 = ds("D02")
    row = next(r for r in rank_features(d02, excluded=e02) if r["feature"] == "f_d20")
    assert row["warnings"] == []
