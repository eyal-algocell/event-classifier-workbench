"""M3-T17: manual threshold, snapping and stepping (REQ-5.3-11, REQ-5.4-06, 07)."""

from __future__ import annotations

import math

import numpy as np

from ecw.core.band import band_front
from ecw.core.criteria import ConfusionPoints, CriterionSpec, choose, snap, snap_band, step
from ecw.core.roc import confusion_curve

X = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
Y = np.array([0, 0, 1, 0, 1], dtype=np.int8)
C = confusion_curve(X, Y, "upper")  # thresholds inf, 4.5, 3.5, 2.5, 1.5, -inf


def test_snap() -> None:
    assert snap(C, 3.4) == 2 and C.thresholds[2] == 3.5
    assert snap(C, 2.6) == 3
    assert snap(C, 100.0) == 0 and snap(C, -100.0) == len(C.thresholds) - 1


def test_step_and_clamp() -> None:
    assert step(C, 2, +1) == 3 and step(C, 2, -1) == 1
    assert step(C, 2, +10) == len(C.thresholds) - 1 and step(C, 2, -10) == 0


def test_manual_criterion_uses_index() -> None:
    p = ConfusionPoints.from_curve(C)
    ch = choose(p, CriterionSpec("manual", {"index": 3}))
    assert ch.index == 3 and ch.criterion == "manual"


def test_reset_to_criterion_is_the_stored_choice() -> None:
    p = ConfusionPoints.from_curve(C)
    computed = choose(p, CriterionSpec("youden"))
    manual = choose(p, CriterionSpec("manual", {"index": snap(C, 1.7)}))
    assert manual.index != computed.index
    assert choose(p, CriterionSpec("youden")) == computed  # deterministic: reset restores it


def test_snap_band_keeps_order() -> None:
    a, b = snap_band(X, 4.2, 1.7)
    assert a <= b and a in {1.5, 2.5} and b in {4.5, 3.5}
    assert not math.isnan(a)
    band_front(X, Y, "inside")  # same candidate edges
