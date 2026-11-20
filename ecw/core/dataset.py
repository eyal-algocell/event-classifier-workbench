"""From a validated raw table to analysis-ready arrays (spec §4, V4–V8).

:func:`prepare` applies the mapping and the user's handling choices:

1. rows without a label are dropped (V4);
2. feature cells are parsed; non-numeric strings become missing (V8); infinite values
   become missing or are clipped (V6); confirmed sentinel values become missing (V7);
3. features whose missing-value policy is ``drop_row`` remove those rows for every
   feature (V5);
4. ``impute_median`` features are filled with the median of the remaining rows;
   ``exclude`` features (the default) leave the row out of that feature's analysis only.

Every choice and the number of rows it affects are recorded for the report (§4, §11.2).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ecw.core.io import RawTable
from ecw.core.mapping import ColumnMapping, parsed
from ecw.core.validate import label_cells


class MissingPolicy(StrEnum):
    EXCLUDE = "exclude"
    IMPUTE_MEDIAN = "impute_median"
    DROP_ROW = "drop_row"


class InfinitePolicy(StrEnum):
    MISSING = "missing"
    CLIP = "clip"


@dataclass(frozen=True)
class HandlingChoices:
    """Per-feature handling for V5–V8. Absent entries mean the spec default."""

    missing: dict[str, MissingPolicy] = field(default_factory=dict)  # V5, default exclude
    infinite: dict[str, InfinitePolicy] = field(default_factory=dict)  # V6, default missing
    sentinel_is_missing: dict[str, bool] = field(default_factory=dict)  # V7, default keep

    def missing_policy(self, feature: str) -> MissingPolicy:
        return self.missing.get(feature, MissingPolicy.EXCLUDE)

    def infinite_policy(self, feature: str) -> InfinitePolicy:
        return self.infinite.get(feature, InfinitePolicy.MISSING)

    def to_dict(self) -> dict[str, Any]:
        return {
            "missing": {k: v.value for k, v in sorted(self.missing.items())},
            "infinite": {k: v.value for k, v in sorted(self.infinite.items())},
            "sentinel_is_missing": dict(sorted(self.sentinel_is_missing.items())),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> HandlingChoices:
        return cls(
            missing={k: MissingPolicy(v) for k, v in d.get("missing", {}).items()},
            infinite={k: InfinitePolicy(v) for k, v in d.get("infinite", {}).items()},
            sentinel_is_missing={k: bool(v) for k, v in d.get("sentinel_is_missing", {}).items()},
        )


@dataclass(frozen=True)
class FeatureView:
    values: NDArray[np.float64]
    y: NDArray[np.int8]
    row_ids: NDArray[np.int64]


@dataclass(frozen=True)
class Dataset:
    features: tuple[str, ...]
    X: NDArray[np.float64]  # rows x features; NaN = missing after V6–V8 handling
    y: NDArray[np.int8]  # 1 = positive (true event)
    row_ids: NDArray[np.int64]
    choices: HandlingChoices
    medians: dict[str, float]
    handling_counts: dict[str, dict[str, int]]
    fingerprint: str

    def _col(self, name: str) -> int:
        try:
            return self.features.index(name)
        except ValueError:
            raise KeyError(f"'{name}' is not a feature") from None

    def feature(self, name: str) -> FeatureView:
        x = self.X[:, self._col(name)]
        if self.choices.missing_policy(name) == MissingPolicy.IMPUTE_MEDIAN:
            filled = np.where(np.isnan(x), self.medians.get(name, np.nan), x)
            keep = ~np.isnan(filled)
            return FeatureView(filled[keep], self.y[keep], self.row_ids[keep])
        keep = ~np.isnan(x)
        return FeatureView(x[keep], self.y[keep], self.row_ids[keep])

    def matrix(
        self, names: list[str] | tuple[str, ...]
    ) -> tuple[NDArray[np.float64], NDArray[np.int8], NDArray[np.int64]]:
        cols = [self._col(n) for n in names]
        X = self.X[:, cols].copy()
        for j, name in enumerate(names):
            if self.choices.missing_policy(name) == MissingPolicy.IMPUTE_MEDIAN:
                X[np.isnan(X[:, j]), j] = self.medians.get(name, np.nan)
        return X, self.y.copy(), self.row_ids.copy()

    @property
    def n_pos(self) -> int:
        return int(self.y.sum())

    @property
    def n_neg(self) -> int:
        return int(len(self.y) - self.y.sum())


def _fingerprint(
    table: RawTable,
    mapping: ColumnMapping,
    choices: HandlingChoices,
    sentinels: dict[str, float],
) -> str:
    h = hashlib.sha256()
    h.update(table.source.sha256.encode())
    read = {"sheet": table.sheet, "delimiter": table.delimiter, "encoding": table.encoding}
    h.update(json.dumps(read, sort_keys=True).encode())
    h.update(json.dumps({k: repr(v) for k, v in sorted(sentinels.items())}).encode())
    h.update(mapping.to_json().encode())
    h.update(json.dumps(choices.to_dict(), sort_keys=True).encode())
    return h.hexdigest()


def feature_column(
    table: RawTable, column: str, choices: HandlingChoices, sentinel: float | None = None
) -> NDArray[np.float64]:
    """One feature column parsed and handled for V6–V8 (all rows of the table)."""
    values, _missing, _bad = parsed(table, column)  # bad and missing -> NaN
    values = values.copy()
    inf = np.isinf(values)
    if inf.any():
        if choices.infinite_policy(column) == InfinitePolicy.CLIP:
            finite = values[np.isfinite(values)]
            lo, hi = (float(finite.min()), float(finite.max())) if finite.size else (np.nan, np.nan)
            values = np.where(values == np.inf, hi, np.where(values == -np.inf, lo, values))
        else:
            values = np.where(inf, np.nan, values)
    if sentinel is not None and choices.sentinel_is_missing.get(column, False):
        values = np.where(values == sentinel, np.nan, values)
    return values


def prepare(
    table: RawTable,
    mapping: ColumnMapping,
    choices: HandlingChoices,
    sentinels: dict[str, float] | None = None,
) -> Dataset:
    if mapping.label is None or mapping.positive is None:
        raise ValueError("prepare() needs a mapping with a label and a positive value")
    sentinels = sentinels or {}
    labels = label_cells(table, mapping).to_numpy()
    labelled = labels != ""
    features = mapping.features
    X = (
        np.column_stack([feature_column(table, f, choices, sentinels.get(f)) for f in features])
        if features
        else np.empty((len(labels), 0))
    )
    X = X[labelled]
    y = (labels[labelled] == mapping.positive).astype(np.int8)
    rows = table.row_ids[labelled]

    counts: dict[str, dict[str, int]] = {}
    drop = np.zeros(len(y), dtype=bool)
    for j, f in enumerate(features):
        n_missing = int(np.isnan(X[:, j]).sum())
        policy = choices.missing_policy(f)
        counts[f] = {policy.value: n_missing}
        if policy == MissingPolicy.DROP_ROW:
            drop |= np.isnan(X[:, j])
    X, y, rows = X[~drop], y[~drop], rows[~drop]
    medians = {
        f: float(np.nanmedian(X[:, j])) if np.isfinite(X[:, j]).any() else float("nan")
        for j, f in enumerate(features)
        if choices.missing_policy(f) == MissingPolicy.IMPUTE_MEDIAN
    }
    return Dataset(
        features,
        X,
        y,
        rows,
        choices,
        medians,
        counts,
        _fingerprint(table, mapping, choices, sentinels),
    )


def handling_summary(
    table: RawTable, mapping: ColumnMapping, choices: HandlingChoices
) -> list[dict[str, Any]]:
    """Per feature: the V5–V8 choice in force and how many cells it applies to.

    Printed in the report's data section (spec §4, §11.2). Cells are counted over all
    rows of the file, as the validation findings are.
    """
    from ecw.core.validate import sentinel_value  # validate imports this module's peers

    out: list[dict[str, Any]] = []
    for f in mapping.features:
        values, missing, bad = parsed(table, f)
        sentinel = sentinel_value(values, table.n_rows)
        out.append(
            {
                "feature": f,
                "missing": {"policy": choices.missing_policy(f).value, "cells": int(missing.sum())},
                "infinite": {
                    "policy": choices.infinite_policy(f).value,
                    "cells": int(np.isinf(values).sum()),
                },
                "sentinel": None
                if sentinel is None
                else {
                    "value": sentinel,
                    "treated_as_missing": bool(choices.sentinel_is_missing.get(f, False)),
                    "cells": int((values == sentinel).sum()),
                },
                "non_numeric": {"policy": "missing", "cells": int(bad.sum())},
            }
        )
    return out
