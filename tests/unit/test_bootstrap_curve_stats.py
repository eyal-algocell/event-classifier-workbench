"""M4-T07: bootstrap CIs for pAUC and TPR at a target FPR (REQ-9.1-04)."""

from __future__ import annotations

import numpy as np
from scipy import integrate, stats

from ecw.core.bootstrap import curve_cis

RNG = np.random.default_rng(21)
Y = np.repeat([0, 1], 2000).astype(np.int8)
X = RNG.normal(size=4000) + 2.0 * Y


def test_ci_contains_analytical() -> None:
    r = curve_cis(X, Y, "upper", B=2000, seed=1, alpha=0.1, target_fpr=0.05)
    raw_pauc, _ = integrate.quad(lambda f: stats.norm.sf(stats.norm.isf(f) - 2.0), 0, 0.1)
    lo, hi = r["pauc"].ci
    assert lo <= raw_pauc <= hi
    tpr = stats.norm.sf(stats.norm.isf(0.05) - 2.0)
    lo, hi = r["tpr_at_target_fpr"].ci
    assert lo <= tpr <= hi


def test_b200_is_a_prefix_of_b2000() -> None:
    a = curve_cis(X, Y, "upper", B=200, seed=5, alpha=0.1, target_fpr=0.05)
    b = curve_cis(X, Y, "upper", B=2000, seed=5, alpha=0.1, target_fpr=0.05)
    assert np.array_equal(a["pauc"].samples, b["pauc"].samples[:200])


def test_deterministic_for_a_seed() -> None:
    a = curve_cis(X, Y, "upper", B=100, seed=9, alpha=0.1, target_fpr=0.05)
    b = curve_cis(X, Y, "upper", B=100, seed=9, alpha=0.1, target_fpr=0.05)
    assert a["pauc"].ci == b["pauc"].ci and a["tpr_at_target_fpr"].ci == b["tpr_at_target_fpr"].ci
