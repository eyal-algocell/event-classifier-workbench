"""M3-T13: Youden, closest to (0,1), balanced accuracy (REQ-5.3-01, 02, 10)."""

from __future__ import annotations

import numpy as np

from ecw.core.criteria import ConfusionPoints, CriterionSpec, choose
from ecw.core.roc import confusion_curve
from tests.helpers.datasets import random_binary, shipped_arrays

TP = np.array([0, 2, 4, 6, 7, 8])
FP = np.array([0, 0, 1, 4, 6, 8])
PTS = ConfusionPoints.from_arrays(TP, FP, 8, 8)


def test_youden_bruteforce() -> None:
    j = TP / 8 - FP / 8
    assert choose(PTS, CriterionSpec("youden")).index == int(np.argmax(j))


def test_closest_bruteforce() -> None:
    d = np.sqrt((FP / 8) ** 2 + (1 - TP / 8) ** 2)
    ch = choose(PTS, CriterionSpec("closest_01"))
    assert ch.index == int(np.argmin(d)) and abs(ch.value - d.min()) < 1e-15


def test_balanced_equals_youden() -> None:
    for seed in range(200):
        x, y = random_binary(80, ties=seed % 2 == 0, seed=seed)
        p = ConfusionPoints.from_curve(confusion_curve(x, y, "upper"))
        assert (
            choose(p, CriterionSpec("max_balanced_accuracy")).index
            == choose(p, CriterionSpec("youden")).index
        )


def test_d01_youden_threshold() -> None:
    feats, y, _ = shipped_arrays("D01")
    c = confusion_curve(feats["f1"], y, "upper")
    ch = choose(ConfusionPoints.from_curve(c), CriterionSpec("youden"))
    assert abs(c.thresholds[ch.index] - 2.0) < 0.3


def test_e5_perfect_separation() -> None:
    x = np.array([1.0, 2.0, 3.0, 10.0, 11.0, 12.0])
    y = np.array([0, 0, 0, 1, 1, 1], dtype=np.int8)
    c = confusion_curve(x, y, "upper")
    ch = choose(ConfusionPoints.from_curve(c), CriterionSpec("youden"))
    assert 3.0 < c.thresholds[ch.index] < 10.0 and ch.value == 1.0
