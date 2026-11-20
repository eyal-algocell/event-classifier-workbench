"""M1-T05: D05 rare_events (spec §12.2)."""

from __future__ import annotations

import pytest

from ecw.synth import generate
from ecw.synth import truth_math as tm

TOL = 5e-4


def test_d05_shape_and_counts() -> None:
    ds = generate("D05")
    assert ds.frame.shape == (10000, 6)
    assert int(ds.frame.label.sum()) == 100


def test_d05_truth() -> None:
    t = generate("D05").truth
    aucs = [f["auc"] for f in t["features"].values()]
    assert aucs == pytest.approx([0.921, 0.760, 0.5, 0.5, 0.5], abs=TOL)
    assert t["always_false_accuracy"] == pytest.approx(0.99, abs=1e-12)
    assert t["features"]["f1"]["average_precision"] == pytest.approx(
        tm.average_precision_equal_variance(2.0, 0.01), rel=1e-9
    )
    assert t["expected"]["pr_promoted"] is True
    assert "V11" in t["expected"]["warnings"]
