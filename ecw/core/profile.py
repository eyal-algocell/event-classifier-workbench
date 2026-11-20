"""Profile screen statistics (spec §4 "Profile screen").

All numbers here describe all rows of the prepared dataset and are labelled as
descriptive only (spec §7.5). AUC and KS columns are filled by the single-feature
engine (M3); until then they are ``None``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from ecw.core.dataset import Dataset

DATA_PART_LABEL = "all data, descriptive only"


@dataclass(frozen=True)
class Summary:
    rows: int
    features: int
    n_pos: int
    n_neg: int
    ratio: str
    prevalence: float
    missing_total: int
    data_part: str = DATA_PART_LABEL


def summary(ds: Dataset) -> Summary:
    n = int(len(ds.y))
    return Summary(
        rows=n,
        features=len(ds.features),
        n_pos=ds.n_pos,
        n_neg=ds.n_neg,
        ratio=f"{ds.n_pos:,} : {ds.n_neg:,}",
        prevalence=ds.n_pos / n if n else float("nan"),
        missing_total=int(np.isnan(ds.X).sum()),
    )


def _stats(x: np.ndarray) -> dict[str, Any]:
    present = x[~np.isnan(x)]
    if present.size == 0:
        return {"min": None, "max": None, "mean": None, "median": None, "std": None, "unique": 0}
    return {
        "min": float(present.min()),
        "max": float(present.max()),
        "mean": float(present.mean()),
        "median": float(np.median(present)),
        "std": float(present.std(ddof=1)) if present.size > 1 else None,
        "unique": int(np.unique(present).size),
    }


def feature_table(ds: Dataset, excluded: set[str]) -> list[dict[str, Any]]:
    """One row per feature: min, max, mean, median, std, missing %, unique, AUC, KS."""
    rows: list[dict[str, Any]] = []
    n = len(ds.y)
    for j, f in enumerate(ds.features):
        x = ds.X[:, j]
        row: dict[str, Any] = {"feature": f, **_stats(x)}
        row["missing_pct"] = 100.0 * float(np.isnan(x).sum()) / n if n else 0.0
        row["auc"] = None
        row["ks"] = None
        row["excluded"] = f in excluded
        rows.append(row)
    return rows


def sort_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Default order: direction-corrected AUC descending; V9-excluded features last."""

    def key(r: dict[str, Any]) -> tuple[bool, float]:
        auc = r.get("auc")
        return (bool(r.get("excluded")), -auc if auc is not None else float("inf"))

    return sorted(rows, key=key)
