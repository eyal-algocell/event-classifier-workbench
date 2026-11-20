"""M4-T06: S3 — Wilson and bootstrap 95% CI coverage for TPR at a fixed threshold (spec §14.4)."""

from __future__ import annotations

import numpy as np
import pytest
from scipy import stats

from ecw.core.bootstrap import fixed_threshold_cis
from ecw.core.ci import wilson
from ecw.synth import generate

pytestmark = pytest.mark.statistical


def test_s3_tpr_coverage() -> None:
    t, d = 0.75, 1.5
    truth = float(stats.norm.sf(t - d))  # TPR of x >= 0.75 for pos N(1.5, 1)
    hits_w = hits_b = 0
    reps = 500
    for r in range(reps):
        ds = generate("D02", seed=5_000 + r)
        y = ds.frame["label"].to_numpy(dtype=np.int8)
        pred = ds.frame["f_d15"].to_numpy() >= t
        tp, P = int((pred & (y == 1)).sum()), int(y.sum())
        lo, hi = wilson(tp, P)
        hits_w += float(lo) <= truth <= float(hi)
        ci = fixed_threshold_cis(pred, y, B=500, seed=r)["tpr"].ci
        hits_b += ci[0] <= truth <= ci[1]
    assert 0.93 <= hits_w / reps <= 0.97, hits_w / reps
    assert 0.93 <= hits_b / reps <= 0.97, hits_b / reps
