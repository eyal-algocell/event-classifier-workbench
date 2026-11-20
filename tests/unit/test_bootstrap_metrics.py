"""M4-T06: fixed-threshold metric CIs (REQ-9.1-04 F1/MCC, REQ-9-01)."""

from __future__ import annotations

import numpy as np

from ecw.core.bootstrap import bootstrap, fixed_threshold_cis
from ecw.core.metrics import compute

RNG = np.random.default_rng(12)
Y = RNG.integers(0, 2, 2000).astype(np.int8)
PRED = np.where(Y == 1, RNG.random(2000) < 0.8, RNG.random(2000) < 0.1)


def test_binomial_shortcut_matches_weight_bootstrap() -> None:
    fast = fixed_threshold_cis(PRED, Y, B=2000, seed=3)

    def stat(key: str):  # type: ignore[no-untyped-def]
        def f(w: np.ndarray) -> float:
            tp = int(w[PRED & (Y == 1)].sum())
            fp = int(w[PRED & (Y == 0)].sum())
            fn = int(w[~PRED & (Y == 1)].sum())
            tn = int(w[~PRED & (Y == 0)].sum())
            return float(compute(tp, fp, fn, tn)[key])

        return f

    for key in ("f1", "mcc", "tpr", "fpr"):
        slow = bootstrap(stat(key), Y, B=2000, seed=4)
        assert abs(fast[key].ci[0] - slow.ci[0]) < 0.01, key
        assert abs(fast[key].ci[1] - slow.ci[1]) < 0.01, key
        assert fast[key].estimate == slow.estimate


def test_grouped_falls_back_to_weight_bootstrap() -> None:
    groups = np.arange(2000) // 10
    r = fixed_threshold_cis(PRED, Y, B=100, seed=1, groups=groups)
    assert r["f1"].method == "grouped"
    assert fixed_threshold_cis(PRED, Y, B=100, seed=1)["f1"].method == "binomial"
