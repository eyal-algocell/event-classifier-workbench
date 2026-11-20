"""M3-T19: P8 and P10 (spec §14.3)."""

from __future__ import annotations

import numpy as np
from hypothesis import assume, given
from hypothesis import strategies as st

from ecw.core.band import band_front
from ecw.core.criteria import ConfusionPoints, CriterionSpec, choose
from ecw.core.roc import confusion_curve
from tests.helpers.datasets import labeled_feature

SPECS = [
    CriterionSpec("youden"),
    CriterionSpec("closest_01"),
    CriterionSpec("max_balanced_accuracy"),
    CriterionSpec("target_fpr", {"alpha": 0.1}),
    CriterionSpec("target_tpr", {"beta": 0.8}),
    CriterionSpec("target_precision", {"p": 0.7}),
    CriterionSpec("max_fbeta", {"beta": 2.0}),
    CriterionSpec("min_cost", {"c_fp": 1.0, "c_fn": 3.0}),
    CriterionSpec("eer"),
    CriterionSpec("max_mcc"),
]


@given(labeled_feature(), st.sampled_from(SPECS), st.sampled_from(["curve", "inside", "outside"]))
def test_p10_point_on_curve(
    data: tuple[np.ndarray, np.ndarray], spec: CriterionSpec, form: str
) -> None:
    x, y = data
    if form == "curve":
        p = ConfusionPoints.from_curve(confusion_curve(x, y, "upper"))
    else:
        p = ConfusionPoints.from_band(band_front(x, y, form))  # type: ignore[arg-type]
    ch = choose(p, spec)
    point = (p.tp[ch.index], p.fp[ch.index])
    assert point in set(zip(p.tp.tolist(), p.fp.tolist(), strict=True))


@given(labeled_feature(), st.sampled_from(SPECS), st.sampled_from(["affine", "exp", "cube"]))
def test_p8_threshold_equivariance(
    data: tuple[np.ndarray, np.ndarray], spec: CriterionSpec, g: str
) -> None:
    x, y = data
    x = np.clip(x, -30, 30)
    fn = {"affine": lambda v: 3 * v + 2, "exp": lambda v: np.exp(v / 3), "cube": lambda v: v**3}[g]
    gx = fn(x)
    assume(len(np.unique(gx)) == len(np.unique(x)))  # strictly increasing in floating point
    c1, c2 = confusion_curve(x, y, "upper"), confusion_curve(gx, y, "upper")
    i1 = choose(ConfusionPoints.from_curve(c1), spec).index
    i2 = choose(ConfusionPoints.from_curve(c2), spec).index
    assert i1 == i2
    t = c2.thresholds[i2]
    if np.isfinite(t):
        u = np.unique(x)
        lo, hi = u[u < c1.thresholds[i1]].max(), u[u > c1.thresholds[i1]].min()
        assert fn(lo) < t <= fn(hi)
