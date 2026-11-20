"""M4-T02: S1 (AUC accuracy) and S2 (95% AUC CI coverage) over 500 replications (spec §14.4)."""

from __future__ import annotations

import numpy as np
import pytest

from ecw.core.ci import delong
from ecw.synth import generate

pytestmark = pytest.mark.statistical
REPS = 500


def _replications(dataset_id: str) -> dict[str, list[tuple[float, float, float, float]]]:
    out: dict[str, list[tuple[float, float, float, float]]] = {}
    for r in range(REPS):
        ds = generate(dataset_id, seed=1_000 + r)
        y = ds.frame["label"].to_numpy(dtype=np.int8)
        for name, info in ds.truth["features"].items():
            res = delong(ds.frame[name].to_numpy(), y, info["direction"])
            lo, hi = res.ci()
            out.setdefault(name, []).append((res.auc, res.se, lo, hi))
    return out


@pytest.fixture(scope="module")
def d02() -> dict[str, list[tuple[float, float, float, float]]]:
    return _replications("D02")


def test_s1_auc_accuracy(d02: dict[str, list[tuple[float, float, float, float]]]) -> None:
    truth = generate("D02").truth["features"]
    for name, rows in d02.items():
        a = truth[name]["auc"]
        within = np.mean([abs(est - a) <= 3 * se for est, se, _, _ in rows])
        assert within >= 0.99, (name, within)


def test_s2_ci_coverage(d02: dict[str, list[tuple[float, float, float, float]]]) -> None:
    truth = generate("D02").truth["features"]
    for name, rows in d02.items():
        a = truth[name]["auc"]
        coverage = np.mean([lo <= a <= hi for _, _, lo, hi in rows])
        assert 0.93 <= coverage <= 0.97, (name, coverage)
    d16 = _replications("D16")["f1"]
    a16 = generate("D16").truth["features"]["f1"]["auc"]
    coverage16 = np.mean([lo <= a16 <= hi for _, _, lo, hi in d16])
    assert 0.93 <= coverage16 <= 0.97, ("D16", coverage16)
