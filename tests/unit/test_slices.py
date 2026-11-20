"""M7-T04: feature-quantile slices (REQ-9.4-02, REQ-9.4-03)."""

from __future__ import annotations

import numpy as np
import pytest
from statsmodels.stats.proportion import proportion_confint

from ecw.core.slices import FeatureQuantiles, SliceProvider, slice_table


def _missed_far(n: int = 4000, seed: int = 0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """True events beyond 40 m are mostly missed (spec §9.4 example)."""
    rng = np.random.default_rng(seed)
    d = rng.uniform(0, 50, n)
    y = (rng.random(n) < 0.5).astype(np.int8)
    p_hit = np.where(d > 40, 0.3, 0.9)
    pred = np.where(y == 1, rng.random(n) < p_hit, rng.random(n) < 0.1)
    return d, y, pred


def test_decile_flags() -> None:
    d, y, pred = _missed_far()
    rows = slice_table(FeatureQuantiles("distance_m"), d[:, None], ["distance_m"], y, pred)
    assert len(rows) == 10
    flagged = [r for r in rows if r["tpr_flag"]]
    assert len(flagged) == 2  # 40–45 and 45–50: the top two deciles
    assert all(r["low"] >= 39.0 for r in flagged)
    assert rows[0]["tpr_flag"] and rows[1]["tpr_flag"]  # flagged slices sort first
    assert not any(r["fpr_flag"] for r in rows)


def test_wilson_cis_and_counts_match_independent_reference() -> None:
    d, y, pred = _missed_far()
    rows = slice_table(FeatureQuantiles("distance_m"), d[:, None], ["distance_m"], y, pred)
    assert sum(r["n"] for r in rows) == len(y)
    for r in rows:
        m = (d >= r["low"]) & (d <= r["high"])
        pos, neg = m & (y == 1), m & (y == 0)
        assert r["n"] == int(m.sum())
        assert r["prevalence"] == pytest.approx(pos.sum() / m.sum())
        tp, fp = int((pred & pos).sum()), int((pred & neg).sum())
        assert r["tpr"] == pytest.approx(tp / pos.sum())
        lo, hi = proportion_confint(tp, int(pos.sum()), alpha=0.05, method="wilson")
        assert r["tpr_ci"] == pytest.approx((lo, hi), abs=1e-9)
        lo, hi = proportion_confint(fp, int(neg.sum()), alpha=0.05, method="wilson")
        assert r["fpr_ci"] == pytest.approx((lo, hi), abs=1e-9)


def test_fpr_flag_when_ci_entirely_above_overall() -> None:
    rng = np.random.default_rng(1)
    n = 4000
    d = rng.uniform(0, 100, n)
    y = (rng.random(n) < 0.5).astype(np.int8)
    pred = np.where(y == 1, rng.random(n) < 0.8, rng.random(n) < np.where(d < 10, 0.6, 0.1))
    rows = slice_table(FeatureQuantiles("d"), d[:, None], ["d"], y, pred)
    assert rows[0]["fpr_flag"] and rows[0]["high"] < 10.5
    assert sum(r["fpr_flag"] for r in rows) == 1
    assert not any(r["tpr_flag"] for r in rows)


def test_range_label() -> None:
    d = np.linspace(0.0, 99.0, 1000)
    y = np.tile([0, 1], 500).astype(np.int8)
    rows = slice_table(FeatureQuantiles("distance_m"), d[:, None], ["distance_m"], y, y == 1)
    labels = sorted(rows, key=lambda r: r["low"])
    assert labels[0]["label"] == "distance_m 0–9.81"
    assert labels[-1]["label"].endswith("–99.0")


def test_ties_stay_in_one_slice_and_fewer_slices_reported() -> None:
    rng = np.random.default_rng(2)
    x = np.concatenate([np.zeros(600), rng.uniform(1, 2, 400)])
    y = (rng.random(1000) < 0.5).astype(np.int8)
    rows = slice_table(FeatureQuantiles("x"), x[:, None], ["x"], y, y == 1)
    zero = [r for r in rows if r["low"] == 0.0]
    assert len(zero) == 1 and zero[0]["high"] == 0.0 and zero[0]["n"] == 600
    assert len(rows) < 10
    assert sum(r["n"] for r in rows) == 1000


def test_small_slices_greyed() -> None:
    rng = np.random.default_rng(3)
    n = 300  # 30 rows per decile: fewer than 20 of at least one class
    d = rng.uniform(0, 1, n)
    y = (rng.random(n) < 0.5).astype(np.int8)
    pred = np.where(d > 0.9, False, y == 1)  # top decile misses every event
    rows = slice_table(FeatureQuantiles("d"), d[:, None], ["d"], y, pred)
    assert all(r["greyed"] for r in rows)
    assert not any(r["tpr_flag"] or r["fpr_flag"] for r in rows)


def test_missing_values_are_left_out_and_counted() -> None:
    d, y, pred = _missed_far(1000)
    d[:50] = np.nan
    rows = slice_table(FeatureQuantiles("d"), d[:, None], ["d"], y, pred)
    assert sum(r["n"] for r in rows) == 950


def test_provider_protocol() -> None:
    class Halves:
        def slices(
            self, X: np.ndarray, names: list[str]
        ) -> list[tuple[str, np.ndarray, float, float]]:
            m = X[:, 0] < 0.5
            return [("low half", m, 0.0, 0.5), ("high half", ~m, 0.5, 1.0)]

    assert isinstance(Halves(), SliceProvider)
    rng = np.random.default_rng(4)
    X = rng.uniform(0, 1, (400, 1))
    y = (rng.random(400) < 0.5).astype(np.int8)
    rows = slice_table(Halves(), X, ["d"], y, y == 1)
    assert {r["label"] for r in rows} == {"low half", "high half"}
