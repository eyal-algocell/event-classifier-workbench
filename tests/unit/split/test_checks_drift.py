"""M5-T07: feature drift, group leakage, duplicates across parts (REQ-7.3-03..05)."""

from __future__ import annotations

import numpy as np
from scipy.stats import ks_2samp
from statsmodels.stats.multitest import multipletests

from ecw.core.split import SplitConfig, SplitMode, split
from ecw.core.split_checks import duplicates_across_parts, feature_drift, group_leakage, holm

RNG = np.random.default_rng(5)


def test_holm_vs_statsmodels() -> None:
    p = RNG.random(25) ** 3
    assert np.allclose(holm(p), multipletests(p, method="holm")[1])


def test_ks_holm() -> None:
    n = 3000
    y = (RNG.random(n) < 0.3).astype(np.int8)
    a = split(SplitConfig(seed=1), y).assignment
    X = RNG.normal(size=(n, 40))
    X[a == 2, 7] += 1.0  # shift one feature in Test only
    r = feature_drift(a, X, [f"f{i}" for i in range(40)])
    assert r.status == "warn" and r.details["flagged"] == ["f7"]
    raw = ks_2samp(X[a == 0, 3], X[a == 2, 3]).pvalue
    assert abs(r.details["p_raw"]["f3"] - raw) < 1e-12


def test_group_leakage() -> None:
    n = 500
    y = (RNG.random(n) < 0.5).astype(np.int8)
    groups = np.repeat(np.arange(50), 10)
    row_split = split(SplitConfig(seed=2), y).assignment
    assert group_leakage(row_split, None).status == "not_applicable"
    leak = group_leakage(row_split, groups)
    assert leak.status == "warn" and leak.details["groups"]
    grouped = split(SplitConfig(mode=SplitMode.GROUPED, seed=2), y, groups=groups).assignment
    assert group_leakage(grouped, groups).status == "pass"


def test_duplicates_across_parts() -> None:
    X = np.arange(40, dtype=float).reshape(20, 2)
    a = np.array([0] * 12 + [1] * 4 + [2] * 4, dtype=np.int8)
    X[16] = X[0]  # Test row equal to a Train row
    X[17] = X[1]
    X[17, 1] = np.nan
    X[1, 1] = np.nan  # NaN in the same position counts as equal
    r = duplicates_across_parts(a, X)
    assert r.status == "warn" and r.details["count"] == 2
