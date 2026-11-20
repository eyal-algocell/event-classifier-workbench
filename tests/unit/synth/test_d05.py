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
    f1 = t["features"]["f1"]
    assert "average_precision" not in f1  # ambiguous: population or finite-sample?
    assert f1["average_precision_population"] == pytest.approx(
        tm.average_precision_equal_variance(2.0, 0.01), rel=1e-9
    )
    mc = f1["average_precision_mc"]
    assert (mc["n"], mc["n_pos"], mc["replications"]) == (10000, 100, 5000)
    assert mc["value"] == pytest.approx(0.276868, abs=1e-6)
    assert mc["method"] == "sklearn.metrics.average_precision_score"
    # At 100 positives the estimator sits well above the population value (S17 uses mc).
    assert mc["value"] - f1["average_precision_population"] > 5 * mc["se"]
    assert t["expected"]["pr_promoted"] is True
    assert "V11" in t["expected"]["warnings"]


def test_d05_mc_value_only_for_the_size_it_was_computed_at() -> None:
    f1 = generate("D05", n=20000).truth["features"]["f1"]
    assert "average_precision_mc" not in f1
