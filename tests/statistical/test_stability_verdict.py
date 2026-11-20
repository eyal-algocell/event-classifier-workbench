"""M4-T08: the stability verdict separates D02 (stable) from D16 (unstable) (REQ-9.2-02)."""

from __future__ import annotations

import numpy as np
import pytest

from ecw.core.criteria import CriterionSpec
from ecw.core.stability import threshold_stability
from ecw.synth import generate

pytestmark = pytest.mark.statistical


@pytest.mark.parametrize(
    ("dataset_id", "feature", "expected"), [("D02", "f_d20", "stable"), ("D16", "f1", "unstable")]
)
def test_d02_stable_d16_unstable(dataset_id: str, feature: str, expected: str) -> None:
    hits = 0
    for r in range(200):
        ds = generate(dataset_id, seed=7_000 + r)
        y = ds.frame["label"].to_numpy(dtype=np.int8)
        res = threshold_stability(
            ds.frame[feature].to_numpy(), y, "upper", CriterionSpec("youden"), B=200, seed=r
        )
        hits += res.verdict == expected
    assert hits / 200 >= 0.95, (dataset_id, hits / 200)
