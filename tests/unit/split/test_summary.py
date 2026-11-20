"""M5-T05: per-part summaries and histograms (REQ-7.2-02, 03)."""

from __future__ import annotations

import numpy as np

from ecw.core.split import SplitConfig, part_histograms, part_summary, split

Y = np.array([1, 0, 0, 1, 0, 0, 0, 1, 0, 0] * 2, dtype=np.int8)


def test_part_summary() -> None:
    r = split(SplitConfig(seed=4), Y)
    rows = part_summary(r, Y)
    assert [p["name"] for p in rows] == ["Train", "Validation", "Test"]
    for part, row in enumerate(rows):
        mask = r.assignment == part
        assert row["rows"] == int(mask.sum())
        assert row["positives"] == int((mask & (Y == 1)).sum())
        assert row["negatives"] == int((mask & (Y == 0)).sum())
        assert row["prevalence"] == row["positives"] / row["rows"]


def test_part_histograms_shared_bins() -> None:
    rng = np.random.default_rng(1)
    y = (rng.random(500) < 0.3).astype(np.int8)
    x = rng.normal(size=500) + y
    r = split(SplitConfig(seed=2), y)
    h = part_histograms(r, x, y)
    assert len(h["parts"]) == 3
    for part, ph in enumerate(h["parts"]):
        mask = r.assignment == part
        assert sum(ph["pos"]) == int((mask & (y == 1)).sum())
        assert sum(ph["neg"]) == int((mask & (y == 0)).sum())
        assert len(ph["pos"]) == len(h["edges"]) - 1
