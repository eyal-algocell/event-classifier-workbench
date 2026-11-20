"""M1-T08: D12 discrete_ties, D16 small_sample (spec §12.2)."""

from __future__ import annotations

import numpy as np
import pytest

from ecw.synth import generate
from ecw.synth import truth_math as tm
from tests.unit.synth.helpers import by_class, mean_ok


def test_d12() -> None:
    ds = generate("D12")
    assert ds.frame.shape == (3000, 2)
    x = ds.frame["count"].to_numpy()
    assert np.issubdtype(x.dtype, np.integer) and (x >= 0).all()
    t = ds.truth
    assert t["features"]["count"]["auc"] == pytest.approx(tm.poisson_auc(3.0, 1.5), abs=1e-12)
    assert t["expected"]["has_ties"] is True
    assert "V7" not in t["expected"]["warnings"]
    pos, neg = by_class(ds.frame, "count")
    assert mean_ok(pos, 3.0, np.sqrt(3.0)) and mean_ok(neg, 1.5, np.sqrt(1.5))


def test_d16() -> None:
    ds = generate("D16")
    assert ds.frame.shape == (60, 2) and int(ds.frame.label.sum()) == 30
    t = ds.truth
    assert t["features"]["f1"]["auc"] == pytest.approx(0.760, abs=5e-4)
    assert "auc_ci_wide" in t["expected"]["warnings"]
    assert t["expected"]["stability"] == "unstable"
