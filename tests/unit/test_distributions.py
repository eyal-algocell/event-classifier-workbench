"""M2-T13: class histograms, KDE, box-plot statistics (REQ-4-15)."""

from __future__ import annotations

import numpy as np
from scipy import stats

from ecw.core.dataset import HandlingChoices, prepare
from ecw.core.profile import box_stats, distribution
from tests.unit.validate.helpers import table

RNG = np.random.default_rng(9)


def ds_for(x: np.ndarray, y: np.ndarray):  # type: ignore[no-untyped-def]
    t, m = table(["1" if v else "0" for v in y], x=[repr(float(v)) for v in x])
    return prepare(t, m, HandlingChoices())


def test_shared_bins() -> None:
    y = np.array([1, 0] * 500)
    x = np.where(y == 1, RNG.normal(2, 1, 1000), RNG.normal(0, 1, 1000))
    d = distribution(ds_for(x, y), "x")
    edges = np.asarray(d["edges"])
    assert 10 <= len(edges) - 1 <= 60
    for cls, key in ((1, "pos_counts"), (0, "neg_counts")):
        expected, _ = np.histogram(x[y == cls], bins=edges)
        assert d[key] == expected.tolist()
        assert sum(d[key]) == int((y == cls).sum())


def test_integer_feature_gets_integer_centred_bins() -> None:
    y = np.array([1, 0] * 300)
    x = np.where(y == 1, RNG.poisson(3, 600), RNG.poisson(1.5, 600)).astype(float)
    edges = np.asarray(distribution(ds_for(x, y), "x")["edges"])
    centres = (edges[:-1] + edges[1:]) / 2
    assert np.allclose(np.diff(edges), 1.0)
    assert np.allclose(centres, np.round(centres))
    assert centres.min() == x.min() and centres.max() == x.max()


def test_kde_matches_scipy() -> None:
    y = np.array([1, 0] * 200)
    x = np.where(y == 1, RNG.normal(1, 1, 400), RNG.normal(0, 2, 400))
    d = distribution(ds_for(x, y), "x")
    grid = np.asarray(d["kde_grid"])
    assert np.allclose(d["pos_kde"], stats.gaussian_kde(x[y == 1])(grid), atol=1e-9)
    assert np.allclose(d["neg_kde"], stats.gaussian_kde(x[y == 0])(grid), atol=1e-9)


def test_box_stats_by_hand() -> None:
    v = np.array([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 40.0])
    b = box_stats(v)
    # numpy's default linear percentiles: q1 = 3.5, median = 6, q3 = 8.5; IQR 5
    assert (b["q1"], b["median"], b["q3"]) == (3.5, 6.0, 8.5)
    assert b["whisker_low"] == 1.0  # lowest point >= 3.5 - 7.5
    assert b["whisker_high"] == 10.0  # highest point <= 8.5 + 7.5 = 16
    assert b["outliers"] == 1


def test_constant_feature_single_bin() -> None:
    y = np.array([1, 0] * 20)
    d = distribution(ds_for(np.full(40, 3.0), y), "x")
    assert len(d["edges"]) == 2
    assert d["pos_counts"] == [20] and d["neg_counts"] == [20]
    assert d["pos_kde"] is None  # no density for a single value


def test_class_without_values_has_empty_density() -> None:
    y = np.array([1] * 30 + [0] * 30)
    x = np.concatenate([RNG.normal(size=30), np.full(30, np.nan)])
    t, m = table(
        ["1" if v else "0" for v in y], x=["" if np.isnan(v) else repr(float(v)) for v in x]
    )
    d = distribution(prepare(t, m, HandlingChoices()), "x")
    assert sum(d["neg_counts"]) == 0 and d["neg_kde"] is None and d["neg_box"] is None
