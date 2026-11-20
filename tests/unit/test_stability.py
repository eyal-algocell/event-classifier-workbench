"""M4-T08: threshold stability (REQ-9.1-05, REQ-9.2-01, REQ-9.2-02)."""

from __future__ import annotations

import numpy as np

from ecw.core.criteria import CriterionSpec
from ecw.core.roc import threshold_grid
from ecw.core.stability import threshold_stability

RNG = np.random.default_rng(31)


def gaussian(n: int, d: float, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    y = np.repeat([0, 1], n // 2).astype(np.int8)
    return rng.normal(size=n) + d * y, y


def test_threshold_distribution() -> None:
    x, y = gaussian(400, 1.5)
    r = threshold_stability(x, y, "upper", CriterionSpec("youden"), B=200, seed=1)
    assert len(r.thresholds) == 200
    grid = set(threshold_grid(x).tolist())
    assert set(r.thresholds.tolist()) <= grid  # every resample threshold is a grid threshold
    assert sum(r.histogram["counts"]) == 200


def test_ranges() -> None:
    x, y = gaussian(400, 1.5)
    r = threshold_stability(x, y, "upper", CriterionSpec("youden"), B=200, seed=1)
    lo, hi = r.threshold_range
    # The range ends are actual resample thresholds (grid values), not interpolations.
    assert lo == np.percentile(r.thresholds, 2.5, method="nearest")
    assert hi == np.percentile(r.thresholds, 97.5, method="nearest")
    assert {lo, hi} <= set(r.thresholds.tolist())
    tprs = [(x[y == 1] >= t).mean() for t in r.thresholds]
    assert r.tpr_range[0] <= np.median(tprs) <= r.tpr_range[1]
    assert 0 <= r.fpr_range[0] <= r.fpr_range[1] <= 1


def test_verdict_text() -> None:
    x, y = gaussian(4000, 2.0)
    stable = threshold_stability(x, y, "upper", CriterionSpec("youden"), B=200, seed=2)
    assert stable.verdict == "stable"
    lo, hi = stable.threshold_range
    from ecw.core.format import format_threshold

    assert stable.text == (
        "Stable: 95% of resamples choose a threshold between "
        f"{format_threshold(lo)} and {format_threshold(hi)}"
    )
    x, y = gaussian(30, 0.5)
    shaky = threshold_stability(x, y, "upper", CriterionSpec("youden"), B=200, seed=2)
    assert shaky.verdict == "unstable"
    assert shaky.text.startswith("Unstable: thresholds range from ")
    assert shaky.text.endswith("; collect more data or use a coarser criterion.")


def test_band_mode_reports_both_edges() -> None:
    y = np.repeat([0, 1], 300).astype(np.int8)
    x = RNG.normal(size=600) * np.where(y == 1, 0.5, 2.0)
    r = threshold_stability(x, y, "inside", CriterionSpec("youden"), B=100, seed=3)
    assert r.edge_ranges is not None and len(r.edge_ranges) == 2
    (alo, ahi), (blo, bhi) = r.edge_ranges
    assert alo <= ahi < 0 < blo <= bhi
