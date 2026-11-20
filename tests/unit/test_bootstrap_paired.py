"""M4-T10: paired bootstrap for differences (REQ-8.6-02 bootstrap half)."""

from __future__ import annotations

import numpy as np

from ecw.core.bootstrap import paired_bootstrap
from ecw.core.roc import confusion_curve, partial_auc

RNG = np.random.default_rng(51)
Y = np.repeat([0, 1], 1000).astype(np.int8)
S1 = RNG.normal(size=2000) + 2.0 * Y
S2 = RNG.normal(size=2000) + 1.0 * Y


def pauc(scores: np.ndarray, w: np.ndarray) -> float:
    return partial_auc(confusion_curve(scores, Y, "upper", weights=w)).raw


def test_identical_scores() -> None:
    r = paired_bootstrap(pauc, Y, S1, S1.copy(), B=100, seed=1)
    assert np.all(r.samples == 0.0) and r.p == 1.0


def test_clearly_better_score() -> None:
    r = paired_bootstrap(pauc, Y, S1, S2, B=500, seed=2)
    assert r.ci[0] > 0 and r.p < 0.01
    assert r.p >= 1 / 500


def test_same_resample_for_both_scores() -> None:
    a = paired_bootstrap(pauc, Y, S1, S2, B=50, seed=3)
    b = paired_bootstrap(pauc, Y, S2, S1, B=50, seed=3)
    assert np.allclose(a.samples, -b.samples)
