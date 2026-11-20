"""Closed-form ground truth for the synthetic datasets (spec §12.1).

Everything here is computed from the generating model with SciPy only. Nothing
imports ``ecw.core``: these values are what the engine is tested against.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy import integrate, optimize, stats

_norm = stats.norm


def auc_equal_variance(d_prime: float) -> float:
    """AUC of two unit-variance Gaussians whose means differ by d' (spec §12.1)."""
    return float(_norm.cdf(d_prime / math.sqrt(2.0)))


def youden_threshold_equal_variance(mu_neg: float, mu_pos: float, sigma: float) -> float:
    """Youden-optimal threshold for equal-variance Gaussians: the midpoint of the means."""
    del sigma  # the midpoint does not depend on the common variance
    return (mu_neg + mu_pos) / 2.0


def auc_mahalanobis(delta: float) -> float:
    """AUC of the optimal linear score for Gaussians with shared covariance."""
    return float(_norm.cdf(delta / math.sqrt(2.0)))


def mahalanobis(
    mean_shift: NDArray[np.float64], cov: NDArray[np.float64]
) -> tuple[float, NDArray[np.float64]]:
    """Mahalanobis distance and the Bayes-optimal linear direction Σ⁻¹·Δμ."""
    w = np.asarray(np.linalg.solve(cov, mean_shift), dtype=np.float64)
    delta = float(math.sqrt(float(mean_shift @ w)))
    return delta, w


def tpr_at_fpr_equal_variance(d_prime: float, fpr: float) -> float:
    return float(_norm.sf(_norm.isf(fpr) - d_prime))


def average_precision_equal_variance(d_prime: float, prevalence: float) -> float:
    """Population average precision for x >= t with pos N(d', 1), neg N(0, 1).

    AP = ∫ precision(t) dTPR(t), integrated over the threshold t.
    """

    def integrand(t: float) -> float:
        tpr = float(_norm.sf(t - d_prime))
        fpr = float(_norm.sf(t))
        denom = prevalence * tpr + (1.0 - prevalence) * fpr
        precision = 1.0 if denom == 0.0 else prevalence * tpr / denom
        return precision * float(_norm.pdf(t - d_prime))

    value, _ = integrate.quad(integrand, -np.inf, np.inf, limit=400, epsabs=1e-12, epsrel=1e-10)
    return float(value)


@dataclass(frozen=True)
class SymmetricBand:
    edge: float
    tpr: float
    fpr: float
    j: float


def same_mean_band(sigma_pos: float, sigma_neg: float) -> SymmetricBand:
    """Youden-optimal band |x| <= c for zero-mean Gaussians with sigma_pos < sigma_neg.

    The optimum is where the class densities cross:
    c² = 2·ln(σ₋/σ₊) / (1/σ₊² − 1/σ₋²).
    """
    if not sigma_pos < sigma_neg:
        raise ValueError("an inside band needs sigma_pos < sigma_neg")
    c = math.sqrt(2.0 * math.log(sigma_neg / sigma_pos) / (1.0 / sigma_pos**2 - 1.0 / sigma_neg**2))
    tpr = float(2.0 * _norm.cdf(c / sigma_pos) - 1.0)
    fpr = float(2.0 * _norm.cdf(c / sigma_neg) - 1.0)
    return SymmetricBand(edge=c, tpr=tpr, fpr=fpr, j=tpr - fpr)


def band_score_auc(sigma_pos: float, sigma_neg: float) -> float:
    """AUC of the score -|x| for zero-mean Gaussians: P(|X₊| < |X₋|) = (2/π)·atan(σ₋/σ₊)."""
    return float(2.0 / math.pi * math.atan(sigma_neg / sigma_pos))


def binormal_auc(a: float, b: float) -> float:
    """AUC of the binormal ROC TPR = Φ(a + b·Φ⁻¹(FPR))."""
    return float(_norm.cdf(a / math.sqrt(1.0 + b * b)))


def binormal_roc(a: float, b: float, fpr: NDArray[np.float64]) -> NDArray[np.float64]:
    with np.errstate(divide="ignore"):
        return np.asarray(_norm.cdf(a + b * _norm.ppf(fpr)), dtype=np.float64)


def poisson_auc(lam_pos: float, lam_neg: float) -> float:
    """P(Xpos > Xneg) + ½·P(Xpos = Xneg) for independent Poisson counts."""
    lam = max(lam_pos, lam_neg)
    upper = int(lam + 40.0 * math.sqrt(lam) + 40.0)  # tail mass far below 1e-17
    k = np.arange(upper + 1)
    pmf_neg = stats.poisson.pmf(k, lam_neg)
    pmf_pos = stats.poisson.pmf(k, lam_pos)
    greater = stats.poisson.sf(k, lam_pos)  # P(Xpos > k)
    return float(np.sum(pmf_neg * (greater + 0.5 * pmf_pos)))


@dataclass(frozen=True)
class OutsideBand:
    low: float
    high: float
    tpr: float
    fpr: float
    j: float


def _crossings(mu_p: float, s_p: float, mu_n: float, s_n: float) -> tuple[float, float]:
    # log N(x; mu_p, s_p) = log N(x; mu_n, s_n)  ->  quadratic in x.
    a = 1.0 / (2 * s_n**2) - 1.0 / (2 * s_p**2)
    b = mu_p / s_p**2 - mu_n / s_n**2
    c = mu_n**2 / (2 * s_n**2) - mu_p**2 / (2 * s_p**2) - math.log(s_p / s_n)
    disc = b * b - 4 * a * c
    if a == 0 or disc <= 0:
        raise ValueError("densities do not cross twice")
    r = math.sqrt(disc)
    lo, hi = sorted(((-b - r) / (2 * a), (-b + r) / (2 * a)))
    return lo, hi


def binormal_outside_band(
    mu_pos: float, sigma_pos: float, mu_neg: float, sigma_neg: float
) -> OutsideBand:
    """Youden-optimal outside band (x < low or x > high) when sigma_pos > sigma_neg."""
    lo, hi = _crossings(mu_pos, sigma_pos, mu_neg, sigma_neg)
    tpr = float(_norm.cdf(lo, mu_pos, sigma_pos) + _norm.sf(hi, mu_pos, sigma_pos))
    fpr = float(_norm.cdf(lo, mu_neg, sigma_neg) + _norm.sf(hi, mu_neg, sigma_neg))
    return OutsideBand(low=lo, high=hi, tpr=tpr, fpr=fpr, j=tpr - fpr)


def best_single_threshold_j(
    mu_pos: float, sigma_pos: float, mu_neg: float, sigma_neg: float
) -> float:
    """Best Youden J over single thresholds in either direction (numerical)."""

    def neg_j(t: float, sign: float) -> float:
        tpr = _norm.sf(t, mu_pos, sigma_pos) if sign > 0 else _norm.cdf(t, mu_pos, sigma_pos)
        fpr = _norm.sf(t, mu_neg, sigma_neg) if sign > 0 else _norm.cdf(t, mu_neg, sigma_neg)
        return -float(tpr - fpr)

    span = 10 * max(sigma_pos, sigma_neg) + abs(mu_pos) + abs(mu_neg)
    best = 0.0
    for sign in (1.0, -1.0):
        grid = np.linspace(-span, span, 4001)
        t0 = grid[int(np.argmin([neg_j(t, sign) for t in grid]))]
        res = optimize.minimize_scalar(
            neg_j, bounds=(t0 - span / 2000, t0 + span / 2000), args=(sign,), method="bounded"
        )
        best = max(best, -float(res.fun))
    return best
