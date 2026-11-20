"""M1-T07: D09 and_rule, D10 xor (spec §12.2)."""

from __future__ import annotations

import numpy as np
import pytest

from ecw.synth import generate
from tests.unit.synth.helpers import prop_ok


def test_d09() -> None:
    ds = generate("D09")
    f = ds.frame
    assert len(f) == 5000
    assert f.distance_m.between(0, 60).all() and f.angle_deg.between(-5, 10).all()
    t = ds.truth
    assert t["rule"] == {"op": "AND", "terms": [["distance_m", "<", 20], ["angle_deg", ">", 2]]}
    assert t["max_accuracy"] == 0.95
    assert t["prevalence_model"] == pytest.approx(0.2100, abs=1e-4)
    assert prop_ok(int(f.label.sum()), len(f), 0.21)
    rule = (f.distance_m < 20) & (f.angle_deg > 2)
    flipped = int((rule.astype(int) != f.label).sum())
    assert flipped == t["flipped_rows"] == 250


def test_d09_rejects_prevalence_argument() -> None:
    with pytest.raises(ValueError, match="class mix"):
        generate("D09", prevalence=0.5)


def test_d10() -> None:
    ds = generate("D10")
    f = ds.frame
    assert len(f) == 4000
    t = ds.truth
    assert t["linear_auc"] == 0.5 and t["max_accuracy"] == 0.95
    assert t["recovering_term"] == "x1*x2"
    flipped = int(((f.x1 * f.x2 > 0).astype(int) != f.label).sum())
    assert flipped == t["flipped_rows"] == 200
    assert prop_ok(int(f.label.sum()), len(f), 0.5)
    assert np.isfinite(f[["x1", "x2"]].to_numpy()).all()


def test_d10_records_model_prevalence() -> None:
    # x1*x2 > 0 has probability 1/2, and symmetric flips keep it at 1/2.
    assert generate("D10").truth["prevalence_model"] == 0.5
