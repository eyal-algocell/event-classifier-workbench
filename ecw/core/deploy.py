"""Deployable linear form in original units (spec §8.5).

A standardized score Σ wₖ·zₖ + b, with zⱼ = (uⱼ − μⱼ)/σⱼ and uⱼ the transformed, imputed
raw value, is rewritten as a sum of terms in uⱼ: linear uⱼ, products uᵢ·uⱼ, squares uⱼ²,
missing indicators, plus an intercept. Every score ECW reports for a fitted model comes
from :meth:`LinearModel.score`, which sums the terms left to right in a fixed order —
the same order the generated snippets use (N32).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ecw.core.preprocess import Preprocessor, Transform


@dataclass(frozen=True)
class Term:
    kind: str  # linear | product | square | missing
    features: tuple[str, ...]
    coef: float


@dataclass(frozen=True)
class LinearModel:
    features: tuple[str, ...]
    transforms: dict[str, Transform]
    medians: dict[str, float]  # imputation values, in transformed units
    terms: tuple[Term, ...]
    intercept: float
    threshold: float = float("nan")
    meta: dict[str, Any] = field(default_factory=dict)

    def _u(self, X: NDArray[np.float64]) -> dict[str, NDArray[np.float64]]:
        out = {}
        for j, f in enumerate(self.features):
            t = self.transforms[f].apply(X[:, j])
            out[f] = np.where(np.isnan(t), self.medians[f], t)
        return out

    def score(self, X: NDArray[np.float64]) -> NDArray[np.float64]:
        X = np.asarray(X, dtype=np.float64)
        u = self._u(X)
        s = np.full(len(X), self.intercept, dtype=np.float64)
        for t in self.terms:
            if t.kind == "linear":
                s = s + t.coef * u[t.features[0]]
            elif t.kind == "product":
                s = s + t.coef * (u[t.features[0]] * u[t.features[1]])
            elif t.kind == "square":
                s = s + t.coef * (u[t.features[0]] * u[t.features[0]])
            else:  # missing indicator
                j = self.features.index(t.features[0])
                raw = self.transforms[t.features[0]].apply(X[:, j])
                s = s + t.coef * np.isnan(raw).astype(np.float64)
        return s

    def predict(self, X: NDArray[np.float64]) -> NDArray[np.bool_]:
        return np.asarray(self.score(X) >= self.threshold)


def to_deployable(pre: Preprocessor, coef: NDArray[np.float64], intercept: float) -> LinearModel:
    names = list(pre.features)
    k = len(names)
    mu, sd = pre.means, pre.stds
    lin = np.zeros(k)
    const = float(intercept)
    prod: dict[tuple[int, int], float] = {}
    sq = np.zeros(k)
    miss: list[tuple[int, float]] = []
    pos = 0
    w = np.asarray(coef, dtype=np.float64)
    for j in range(k):  # z_j = (u_j - mu_j) / sd_j
        lin[j] += w[pos] / sd[j]
        const -= w[pos] * mu[j] / sd[j]
        pos += 1
    for j in pre.indicators:
        miss.append((j, float(w[pos])))
        pos += 1
    for i, j in pre.pairs:  # v z_i z_j
        v = w[pos]
        pos += 1
        prod[(i, j)] = prod.get((i, j), 0.0) + v / (sd[i] * sd[j])
        lin[i] -= v * mu[j] / (sd[i] * sd[j])
        lin[j] -= v * mu[i] / (sd[i] * sd[j])
        const += v * mu[i] * mu[j] / (sd[i] * sd[j])
    if pre.squares:
        for j in range(k):
            v = w[pos]
            pos += 1
            sq[j] += v / (sd[j] ** 2)
            lin[j] -= 2 * v * mu[j] / (sd[j] ** 2)
            const += v * mu[j] ** 2 / (sd[j] ** 2)
    terms: list[Term] = [Term("linear", (names[j],), float(lin[j])) for j in range(k)]
    terms += [Term("missing", (names[j],), c) for j, c in miss]
    terms += [Term("product", (names[i], names[j]), c) for (i, j), c in prod.items()]
    terms += [Term("square", (names[j],), float(sq[j])) for j in range(k) if pre.squares]
    return LinearModel(
        tuple(names),
        {f: pre.transforms[j] for j, f in enumerate(names)},
        {f: float(pre.medians[j]) for j, f in enumerate(names)},
        tuple(terms),
        const,
    )
