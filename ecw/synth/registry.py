"""Synthetic dataset registry (spec §12.1).

One generator function per dataset. Every parameter is an argument, so tests can
build any size. A generator receives its own seeded NumPy generator and the exact
class counts, and returns the unshuffled frame plus the dataset-specific part of the
ground truth; :func:`generate` shuffles the rows and adds the generation metadata.

This module must not import ``ecw.core``: the truth it records is what the engine is
tested against.
"""

from __future__ import annotations

import zlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

DEFAULT_SEED = 20261120
LABEL = "label"
V2_IDS = frozenset({"D14", "D15"})


class NotInThisVersion(KeyError):
    """The dataset belongs to a later release (spec §16)."""


@dataclass(frozen=True)
class SynthDataset:
    id: str
    name: str
    frame: pd.DataFrame
    truth: dict[str, Any]
    label_column: str = LABEL


# Signature: (rng, n_pos, n_neg, /, *, <dataset parameters>) -> (frame, truth).
# A keyword the generator does not declare raises TypeError.
Generator = Callable[..., tuple[pd.DataFrame, dict[str, Any]]]


@dataclass(frozen=True)
class _Spec:
    id: str
    name: str
    n: int
    prevalence: float | None  # None: the generating model fixes the class mix
    fn: Generator
    demonstrates: str


_REGISTRY: dict[str, _Spec] = {}


def register(
    dataset_id: str, name: str, *, n: int, prevalence: float | None, demonstrates: str
) -> Callable[[Generator], Generator]:
    def deco(fn: Generator) -> Generator:
        if dataset_id in _REGISTRY:
            raise ValueError(f"{dataset_id} registered twice")
        _REGISTRY[dataset_id] = _Spec(dataset_id, name, n, prevalence, fn, demonstrates)
        return fn

    return deco


def registered_ids() -> list[str]:
    return sorted(_REGISTRY)


def spec_of(dataset_id: str) -> _Spec:
    if dataset_id in V2_IDS:
        raise NotInThisVersion(f"{dataset_id} is planned for v2 (spec §16)")
    try:
        return _REGISTRY[dataset_id]
    except KeyError:
        raise KeyError(f"unknown dataset {dataset_id!r}; known: {registered_ids()}") from None


def dataset_rng(seed: int, dataset_id: str, purpose: str) -> np.random.Generator:
    """Independent stream per (seed, dataset, purpose)."""
    words = [
        seed & 0xFFFFFFFF,
        seed >> 32,
        zlib.crc32(dataset_id.encode()),
        zlib.crc32(purpose.encode()),
    ]
    return np.random.default_rng(np.random.SeedSequence(words))


def class_counts(n: int, prevalence: float) -> tuple[int, int]:
    if not 0.0 < prevalence < 1.0:
        raise ValueError(f"prevalence must be in (0, 1), got {prevalence}")
    n_pos = round(n * prevalence)
    if n_pos < 1 or n_pos > n - 1:
        raise ValueError(f"n={n}, prevalence={prevalence} does not give both classes")
    return n_pos, n - n_pos


def generate(
    dataset_id: str,
    *,
    n: int | None = None,
    prevalence: float | None = None,
    seed: int = DEFAULT_SEED,
    **params: Any,
) -> SynthDataset:
    spec = spec_of(dataset_id)
    n = spec.n if n is None else n
    if spec.prevalence is None:
        if prevalence is not None:
            raise ValueError(f"{dataset_id}: the class mix is set by the generating model")
        n_pos, n_neg = n, 0  # generator decides labels from n
    else:
        n_pos, n_neg = class_counts(n, spec.prevalence if prevalence is None else prevalence)
    frame, truth_extra = spec.fn(dataset_rng(seed, dataset_id, "data"), n_pos, n_neg, **params)
    order = dataset_rng(seed, dataset_id, "shuffle").permutation(len(frame))
    frame = frame.iloc[order].reset_index(drop=True)
    labels = frame[LABEL]
    observed = float((labels == 1).mean()) if labels.dtype != object else None
    truth: dict[str, Any] = {
        "id": spec.id,
        "name": spec.name,
        "demonstrates": spec.demonstrates,
        "seed": seed,
        "n": int(len(frame)),
        "prevalence": spec.prevalence if prevalence is None else prevalence,
        "observed_prevalence": observed,
        "params": dict(params),
        **truth_extra,
    }
    truth.setdefault("expected", {}).setdefault("warnings", [])
    truth.setdefault("tolerances", {})
    return SynthDataset(spec.id, spec.name, frame, truth)


def two_class_frame(pos: dict[str, np.ndarray], neg: dict[str, np.ndarray]) -> pd.DataFrame:
    """Stack positive then negative rows with an integer 1/0 label column."""
    n_pos = len(next(iter(pos.values())))
    n_neg = len(next(iter(neg.values())))
    data = {k: np.concatenate([pos[k], neg[k]]) for k in pos}
    data[LABEL] = np.concatenate([np.ones(n_pos, dtype=np.int64), np.zeros(n_neg, dtype=np.int64)])
    return pd.DataFrame(data)
