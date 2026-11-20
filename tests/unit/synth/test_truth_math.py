"""M1-T02: analytical ground truth (REQ-12.1-04).

Expected values are the numbers printed in spec §12.2, or independent
re-derivations written out in the test (double sums, a different integration
variable), never output of ECW code.
"""

from __future__ import annotations

import math

import numpy as np
import pytest
from scipy import integrate, stats

from ecw.synth import truth_math as tm

TOL = 5e-4  # spec values are printed to three decimals


@pytest.mark.parametrize(
    ("d", "auc"),
    [(0, 0.500), (0.5, 0.638), (1, 0.760), (1.5, 0.856), (2, 0.921), (3, 0.983), (4, 0.998)],
)
def test_auc_equal_variance_matches_spec_table(d: float, auc: float) -> None:
    assert tm.auc_equal_variance(d) == pytest.approx(auc, abs=TOL)


def test_youden_threshold_is_midpoint_of_means() -> None:
    assert tm.youden_threshold_equal_variance(0.0, 4.0, 1.0) == 2.0
    assert tm.youden_threshold_equal_variance(0.0, -1.5, 1.0) == -0.75


@pytest.mark.parametrize(("delta", "auc"), [(math.sqrt(2), 0.841), (math.sqrt(3), 0.890)])
def test_auc_mahalanobis_d06(delta: float, auc: float) -> None:
    assert tm.auc_mahalanobis(delta) == pytest.approx(auc, abs=TOL)


def test_mahalanobis_suppressor_d07() -> None:
    delta, w = tm.mahalanobis(np.array([1.0, 0.0]), np.array([[1.0, 0.8], [0.8, 1.0]]))
    assert tm.auc_mahalanobis(delta) == pytest.approx(0.881, abs=TOL)
    assert w[1] / w[0] == pytest.approx(-0.8, abs=1e-12)


def test_same_mean_band_d04() -> None:
    band = tm.same_mean_band(sigma_pos=0.5, sigma_neg=2.0)
    assert band.edge == pytest.approx(0.860, abs=TOL)
    assert band.tpr == pytest.approx(0.915, abs=TOL)
    assert band.fpr == pytest.approx(0.333, abs=TOL)
    assert band.j == pytest.approx(0.582, abs=TOL)


def test_same_mean_band_is_the_youden_optimum() -> None:
    band = tm.same_mean_band(sigma_pos=0.5, sigma_neg=2.0)
    for c in np.linspace(0.05, 3.0, 300):
        j = (2 * stats.norm.cdf(c / 0.5) - 1) - (2 * stats.norm.cdf(c / 2.0) - 1)
        assert j <= band.j + 1e-12


def test_binormal_auc_d11() -> None:
    # pos N(1, 2^2), neg N(0, 1): a = 1/2, b = 1/2; AUC = P(Xp > Xn) = Phi(1 / sqrt(5)).
    assert tm.binormal_auc(0.5, 0.5) == pytest.approx(0.673, abs=TOL)
    assert tm.binormal_auc(0.5, 0.5) == pytest.approx(stats.norm.cdf(1 / math.sqrt(5)), abs=1e-12)


def test_poisson_auc_equals_direct_double_sum() -> None:
    pos, neg = stats.poisson(3.0), stats.poisson(1.5)
    k = np.arange(61)
    pp, pn = pos.pmf(k), neg.pmf(k)
    direct = sum(pp[i] * pn[j] * (1.0 if i > j else 0.5 if i == j else 0.0) for i in k for j in k)
    assert tm.poisson_auc(3.0, 1.5) == pytest.approx(direct, abs=1e-12)


def test_average_precision_by_another_parametrization() -> None:
    # Integrate precision over FPR instead of over the threshold.
    d, pi = 2.0, 0.01

    def precision_at_fpr(f: float) -> float:
        t = stats.norm.isf(f)
        tpr = stats.norm.sf(t - d)
        return pi * tpr / (pi * tpr + (1 - pi) * f)

    def dtpr_dfpr(f: float) -> float:
        t = stats.norm.isf(f)
        return float(stats.norm.pdf(t - d) / stats.norm.pdf(t))

    expected, _ = integrate.quad(lambda f: precision_at_fpr(f) * dtpr_dfpr(f), 0, 1, limit=400)
    assert tm.average_precision_equal_variance(d, pi) == pytest.approx(expected, rel=1e-6)


def test_tpr_at_fpr_equal_variance() -> None:
    assert tm.tpr_at_fpr_equal_variance(2.5, 0.01) == pytest.approx(0.569, abs=TOL)


def test_outside_band_beats_single_threshold_d11() -> None:
    out = tm.binormal_outside_band(mu_pos=1.0, sigma_pos=2.0, mu_neg=0.0, sigma_neg=1.0)
    # Density crossings: 3x^2 + 2x - (1 + 8 ln 2) = 0.
    roots = np.roots([3.0, 2.0, -(1 + 8 * math.log(2))])
    assert sorted([out.low, out.high]) == pytest.approx(sorted(roots), abs=1e-9)
    single = tm.best_single_threshold_j(mu_pos=1.0, sigma_pos=2.0, mu_neg=0.0, sigma_neg=1.0)
    assert out.j > single + 0.02
