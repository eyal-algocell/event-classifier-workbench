"""M3-T14: P9 (spec §14.3)."""

from __future__ import annotations

import numpy as np
from hypothesis import given
from hypothesis import strategies as st

from ecw.core.criteria import ConfusionPoints, CriterionSpec, choose
from ecw.core.roc import confusion_curve
from tests.helpers.datasets import labeled_feature


@given(labeled_feature(), st.floats(0.0001, 0.9999))
def test_p9_target_fpr(data: tuple[np.ndarray, np.ndarray], alpha: float) -> None:
    x, y = data
    c = confusion_curve(x, y, "upper")
    p = ConfusionPoints.from_curve(c)
    ch = choose(p, CriterionSpec("target_fpr", {"alpha": alpha}))
    assert p.fpr[ch.index] <= alpha
    assert not ((p.fpr <= alpha) & (p.tpr > p.tpr[ch.index])).any()
    # measured directly on the data at the chosen threshold
    called = x >= c.thresholds[ch.index]
    assert ((called & (y == 0)).sum() / (y == 0).sum()) <= alpha
