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
    # Scale by the largest magnitude so sums and squares cannot overflow (E8: ±1e300).
    scale = float(np.abs(present).max()) or 1.0
    scaled = present / scale
    return {
        "min": float(present.min()),
        "max": float(present.max()),
        "mean": float(scaled.mean() * scale),
        "median": float(np.median(scaled) * scale),
        "std": float(scaled.std(ddof=1) * scale) if present.size > 1 else None,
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


MIN_BINS, MAX_BINS = 10, 60
KDE_POINTS = 200


def _scale_of(v: np.ndarray) -> float:
    """Largest magnitude, used to work in [-1, 1] so nothing overflows (E8)."""
    m = float(np.abs(v).max()) if v.size else 0.0
    return m if m > 0 and np.isfinite(m) else 1.0


def _bin_edges_unit(v: np.ndarray) -> np.ndarray:
    lo, hi = float(v.min()), float(v.max())
    if lo == hi:
        return np.array([lo - 0.5, hi + 0.5])
    q75, q25 = np.percentile(v, [75, 25])
    width = 2.0 * (q75 - q25) / np.cbrt(v.size)
    n_bins = int(np.ceil((hi - lo) / width)) if width > 0 else MIN_BINS
    return np.linspace(lo, hi, int(np.clip(n_bins, MIN_BINS, MAX_BINS)) + 1)


def bin_edges(values: np.ndarray) -> np.ndarray:
    """Shared histogram edges for both classes.

    Integer-valued features with a span of at most 60 get one bin per integer, centred on
    it; otherwise Freedman–Diaconis on the pooled data, clamped to 10–60 bins. A constant
    feature gets a single bin. Computed on values scaled to [-1, 1], so extreme
    magnitudes cannot overflow.
    """
    v = values[np.isfinite(values)]
    if v.size == 0:
        return np.array([0.0, 1.0])
    lo, hi = float(v.min()), float(v.max())
    if lo == hi:
        return np.array([lo - 0.5, hi + 0.5])
    if np.all(v == np.round(v)) and abs(hi) < 2**52 and abs(lo) < 2**52 and hi - lo <= MAX_BINS:
        return np.arange(lo - 0.5, hi + 1.0, 1.0)
    scale = _scale_of(v)
    return _bin_edges_unit(v / scale) * scale


def _histogram(values: np.ndarray, edges: np.ndarray) -> list[int]:
    """Counts on the given edges, computed in scaled space so subnormal edges stay ordered."""
    scale = max(_scale_of(edges[np.isfinite(edges)]), _scale_of(values))
    return [int(c) for c in np.histogram(values / scale, bins=edges / scale)[0]]


def box_stats(values: np.ndarray) -> dict[str, Any] | None:
    """Quartiles (linear interpolation), Tukey whiskers at 1.5 IQR, outlier count."""
    v = np.sort(values[np.isfinite(values)])
    if v.size == 0:
        return None
    scale = _scale_of(v)
    u = v / scale  # percentiles interpolate (a + b); scaling keeps that finite
    q1, med, q3 = (float(q) for q in np.percentile(u, [25, 50, 75]))
    iqr = q3 - q1
    inside = u[(u >= q1 - 1.5 * iqr) & (u <= q3 + 1.5 * iqr)]
    return {
        "q1": q1 * scale,
        "median": med * scale,
        "q3": q3 * scale,
        "whisker_low": float(inside.min()) * scale,
        "whisker_high": float(inside.max()) * scale,
        "outliers": int(v.size - inside.size),
    }


def _kde(values: np.ndarray, grid: np.ndarray) -> list[float] | None:
    """Gaussian KDE on the grid, or None when it is not defined or not representable."""
    from scipy import stats

    v = values[np.isfinite(values)]
    if v.size < 2 or np.ptp(v) == 0:
        return None
    scale = _scale_of(v)
    try:
        with np.errstate(all="ignore"):
            density = stats.gaussian_kde(v / scale)(grid / scale) / scale
    except (np.linalg.LinAlgError, ValueError):
        return None  # singular covariance, e.g. all values in a few subnormal steps
    if not np.all(np.isfinite(density)):
        return None
    return [float(d) for d in density]


def distribution(ds: Dataset, feature: str) -> dict[str, Any]:
    """Class-conditional histograms on shared bins, KDE lines and box statistics."""
    view = ds.feature(feature)
    x, y = view.values, view.y
    edges = bin_edges(x)
    pos, neg = x[y == 1], x[y == 0]
    grid = np.linspace(edges[0] / 2, edges[-1] / 2, KDE_POINTS) * 2  # no overflow at ±max
    return {
        "feature": feature,
        "edges": [float(e) for e in edges],
        "pos_counts": _histogram(pos, edges),
        "neg_counts": _histogram(neg, edges),
        "kde_grid": [float(g) for g in grid],
        "pos_kde": _kde(pos, grid),
        "neg_kde": _kde(neg, grid),
        "pos_box": box_stats(pos),
        "neg_box": box_stats(neg),
        "data_part": DATA_PART_LABEL,
    }


def correlation(ds: Dataset) -> dict[str, Any]:
    """Spearman correlation (pairwise-complete rows), clustered by average linkage on 1 − |ρ|.

    Constant features have no defined correlation: they are placed last with NaN
    off-diagonal entries.
    """
    import pandas as pd
    from scipy.cluster.hierarchy import leaves_list, linkage
    from scipy.spatial.distance import squareform

    frame = pd.DataFrame(ds.X, columns=list(ds.features))
    varying = [f for f in ds.features if frame[f].nunique(dropna=True) > 1]
    constant = [f for f in ds.features if f not in varying]
    from ecw.core.correlate import pairwise_spearman

    rho = pairwise_spearman(frame[varying].to_numpy(dtype=np.float64))
    order = list(varying)
    if len(varying) > 2:
        dist = 1.0 - np.abs(np.nan_to_num(rho, nan=0.0))
        np.fill_diagonal(dist, 0.0)
        dist = (dist + dist.T) / 2.0
        tree = linkage(squareform(dist, checks=False), method="average")
        order = [varying[i] for i in leaves_list(tree)]
    full = order + constant
    index = {f: i for i, f in enumerate(varying)}
    k = len(full)
    mat = np.full((k, k), np.nan)
    for i, p in enumerate(full):
        for j, q in enumerate(full):
            if p == q:
                mat[i, j] = 1.0
            elif p in index and q in index:
                mat[i, j] = rho[index[p], index[q]]
    return {
        "order": full,
        "matrix": [[None if np.isnan(v) else float(v) for v in row] for row in mat],
        "method": "spearman",
        "data_part": DATA_PART_LABEL,
    }
