"""M4-T05: P11 (bootstrap) and P14 (spec §14.3)."""

from __future__ import annotations

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from ecw.core.bootstrap import bootstrap
from ecw.core.criteria import ConfusionPoints, CriterionSpec, choose
from ecw.core.metrics import compute
from ecw.core.roc import auc, confusion_curve, partial_auc
from tests.helpers.datasets import labeled_feature


@settings(max_examples=40)
@given(labeled_feature(min_size=6, max_size=60), st.integers(0, 2**31 - 1))
def test_p14_ci_contains_estimate(data: tuple[np.ndarray, np.ndarray], seed: int) -> None:
    x, y = data
    t = float(np.median(x))

    def stats(w: np.ndarray) -> dict[str, float]:
        c = confusion_curve(x, y, "upper", weights=w)
        k = choose(ConfusionPoints.from_curve(c), CriterionSpec("target_fpr", {"alpha": 0.2})).index
        m = compute(
            int(w[(x >= t) & (y == 1)].sum()),
            int(w[(x >= t) & (y == 0)].sum()),
            int(w[(x < t) & (y == 1)].sum()),
            int(w[(x < t) & (y == 0)].sum()),
        )
        return {
            "auc": auc(c),
            "pauc": partial_auc(c).raw,
            "f1": m["f1"],
            "mcc": m["mcc"],
            "tpr_at_fpr": float(c.tpr[k]),
        }

    for key in ("auc", "pauc", "f1", "mcc", "tpr_at_fpr"):
        r = bootstrap(lambda w, k=key: stats(w)[k], y, B=200, seed=seed)  # type: ignore[misc]
        if np.isnan(r.estimate):
            continue
        assert r.ci[0] <= r.estimate <= r.ci[1], key


def test_p11_bootstrap_seed() -> None:
    x = np.random.default_rng(0).normal(size=100)
    y = (np.arange(100) % 3 == 0).astype(np.int8)

    def stat(w: np.ndarray) -> float:
        return auc(confusion_curve(x, y, "upper", weights=w))

    assert np.array_equal(
        bootstrap(stat, y, B=30, seed=5).samples, bootstrap(stat, y, B=30, seed=5).samples
    )
