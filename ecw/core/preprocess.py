"""Model preprocessing (spec §8.2).

Order, all fitted on Train only and then applied unchanged to Validation and Test:

1. optional per-feature transform: log(x + c), signed square root, or clipping at
   Train percentiles;
2. median imputation (Train medians of the transformed values);
3. z-score standardization (Train mean and population standard deviation, as
   scikit-learn's StandardScaler);
4. optional missing-indicator columns (0/1, one per feature that had a missing value in
   Train), not standardized;
5. optional interaction terms z_i·z_j and squares z_i², built from the standardized
   columns.
"""

from __future__ import annotations

import itertools
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

TransformKind = Literal["identity", "log", "signed_sqrt", "clip"]


@dataclass(frozen=True)
class Transform:
    kind: TransformKind
    params: dict[str, float] = field(default_factory=dict)

    @classmethod
    def identity(cls) -> Transform:
        return cls("identity")

    @classmethod
    def fit(cls, kind: TransformKind, x_train: NDArray[np.float64], **opts: float) -> Transform:
        x = np.asarray(x_train, dtype=np.float64)
        present = x[~np.isnan(x)]
        if kind == "identity":
            return cls("identity")
        if kind == "log":
            c = float(opts.get("c", 0.0))
            if present.size and present.min() + c <= 0:
                raise ValueError(f"log(x + {c:g}) needs x + c > 0 on Train; choose a larger c")
            return cls("log", {"c": c})
        if kind == "signed_sqrt":
            return cls("signed_sqrt")
        if kind == "clip":
            lo_p, hi_p = float(opts.get("lo", 1.0)), float(opts.get("hi", 99.0))
            if present.size == 0:
                raise ValueError("clipping needs percentiles, but the column has no Train values")
            low, high = (float(v) for v in np.percentile(present, [lo_p, hi_p]))
            return cls("clip", {"lo_pct": lo_p, "hi_pct": hi_p, "low": low, "high": high})
        raise ValueError(f"unknown transform {kind!r}")

    def apply(self, x: NDArray[np.float64]) -> NDArray[np.float64]:
        x = np.asarray(x, dtype=np.float64)
        if self.kind == "log":
            z = x + self.params["c"]
            with np.errstate(invalid="ignore", divide="ignore"):
                # out of domain (x + c <= 0) reads as missing, like the exported snippet
                return np.asarray(np.where(z > 0, np.log(z), np.nan), dtype=np.float64)
        if self.kind == "signed_sqrt":
            return np.asarray(np.sign(x) * np.sqrt(np.abs(x)), dtype=np.float64)
        if self.kind == "clip":
            return np.asarray(np.clip(x, self.params["low"], self.params["high"]), dtype=np.float64)
        return x

    def to_json(self) -> dict[str, Any]:
        return {"kind": self.kind, "params": dict(self.params)}

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> Transform:
        return cls(d["kind"], {k: float(v) for k, v in d.get("params", {}).items()})


def out_of_domain(
    transforms: Mapping[str, Transform], X: NDArray[np.float64], features: Sequence[str]
) -> dict[str, int]:
    """Present values a log transform cannot take (x + c <= 0), per feature.

    ``Transform.apply`` reads them as missing (as the exported snippet does); this count
    lets the UI and report say so, since Train is checked at fit time but Validation and
    Test are not.
    """
    out: dict[str, int] = {}
    for j, f in enumerate(features):
        t = transforms.get(f)
        if t is None or t.kind != "log":
            continue
        x = np.asarray(X[:, j], dtype=np.float64)
        n = int(((~np.isnan(x)) & (x + t.params["c"] <= 0)).sum())
        if n:
            out[f] = n
    return out


@dataclass(frozen=True)
class Preprocessor:
    features: tuple[str, ...]
    transforms: tuple[Transform, ...]
    medians: NDArray[np.float64]
    means: NDArray[np.float64]
    stds: NDArray[np.float64]
    indicators: tuple[int, ...]  # feature indices with a missing-indicator column
    pairs: tuple[tuple[int, int], ...]
    squares: bool
    notes: tuple[str, ...] = ()

    @classmethod
    def fit(
        cls,
        X_train: NDArray[np.float64],
        features: list[str] | tuple[str, ...],
        *,
        transforms: dict[str, tuple[TransformKind, dict[str, float]]] | None = None,
        missing_indicator: bool = False,
        pairs: Literal["all"] | list[tuple[str, str]] | None = None,
        squares: bool = False,
    ) -> Preprocessor:
        X = np.asarray(X_train, dtype=np.float64)
        names = tuple(features)
        transforms = transforms or {}
        tf = tuple(
            Transform.fit(transforms[f][0], X[:, j], **transforms[f][1])
            if f in transforms
            else Transform.identity()
            for j, f in enumerate(names)
        )
        T = np.column_stack([t.apply(X[:, j]) for j, t in enumerate(tf)]) if names else X
        medians = np.array(
            [
                float(np.nanmedian(T[:, j])) if (~np.isnan(T[:, j])).any() else 0.0
                for j in range(len(names))
            ]
        )
        filled = np.where(np.isnan(T), medians, T)
        means = filled.mean(axis=0)
        stds = filled.std(axis=0)
        notes = tuple(f"constant_in_train:{names[j]}" for j in np.flatnonzero(stds == 0))
        stds = np.where(stds == 0, 1.0, stds)
        indicators = (
            tuple(int(j) for j in np.flatnonzero(np.isnan(T).any(axis=0)))
            if missing_indicator
            else ()
        )
        index = {f: j for j, f in enumerate(names)}
        if pairs == "all":
            pair_idx = tuple(itertools.combinations(range(len(names)), 2))
        elif pairs:
            pair_idx = tuple((index[a], index[b]) for a, b in pairs)
        else:
            pair_idx = ()
        return cls(names, tf, medians, means, stds, indicators, pair_idx, squares, notes)

    @property
    def names(self) -> list[str]:
        out = list(self.features)
        out += [f"{self.features[j]}__missing" for j in self.indicators]
        out += [f"{self.features[i]}*{self.features[j]}" for i, j in self.pairs]
        if self.squares:
            out += [f"{f}^2" for f in self.features]
        return out

    def _transformed(self, X: NDArray[np.float64]) -> NDArray[np.float64]:
        X = np.asarray(X, dtype=np.float64)
        return np.column_stack([t.apply(X[:, j]) for j, t in enumerate(self.transforms)])

    def standardize_only(self, X: NDArray[np.float64]) -> NDArray[np.float64]:
        T = self._transformed(X)
        filled = np.where(np.isnan(T), self.medians, T)
        return np.asarray((filled - self.means) / self.stds, dtype=np.float64)

    def transform(self, X: NDArray[np.float64]) -> NDArray[np.float64]:
        T = self._transformed(X)
        Z = (np.where(np.isnan(T), self.medians, T) - self.means) / self.stds
        cols = [Z]
        if self.indicators:
            cols.append(np.isnan(T[:, list(self.indicators)]).astype(np.float64))
        if self.pairs:
            cols.append(np.column_stack([Z[:, i] * Z[:, j] for i, j in self.pairs]))
        if self.squares:
            cols.append(Z * Z)
        return np.asarray(np.column_stack(cols), dtype=np.float64)
