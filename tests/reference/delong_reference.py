"""Independent DeLong reference, O(n₊·n₋), written from DeLong, DeLong & Clarke-Pearson (1988).

Structural components: ψ(X, Y) = 1 if X > Y, ½ if X = Y, 0 otherwise.
V10(Xᵢ) = mean over negatives of ψ(Xᵢ, Yⱼ); V01(Yⱼ) = mean over positives of ψ(Xᵢ, Yⱼ).
Var(AUC) = S10/m + S01/n with S the sample (co)variances (ddof = 1).
Used only by tests; production code uses the midrank algorithm.
"""

from __future__ import annotations

import numpy as np


def components(scores: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    pos, neg = scores[y == 1], scores[y == 0]
    psi = (pos[:, None] > neg[None, :]).astype(float) + 0.5 * (pos[:, None] == neg[None, :])
    return psi.mean(axis=1), psi.mean(axis=0)


def auc_and_variance(scores: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    v10, v01 = components(scores, y)
    m, n = len(v10), len(v01)
    var = np.var(v10, ddof=1) / m + np.var(v01, ddof=1) / n
    return float(v10.mean()), float(var)


def paired(s1: np.ndarray, s2: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """(ΔAUC = AUC1 − AUC2, Var(Δ))."""
    a10, a01 = components(s1, y)
    b10, b01 = components(s2, y)
    m, n = len(a10), len(a01)
    s10 = np.cov(np.vstack([a10, b10]), ddof=1)
    s01 = np.cov(np.vstack([a01, b01]), ddof=1)
    s = s10 / m + s01 / n
    return float(a10.mean() - b10.mean()), float(s[0, 0] + s[1, 1] - 2 * s[0, 1])
