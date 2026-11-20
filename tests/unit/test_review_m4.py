"""M4 review fixes: each test reproduces one finding."""

from __future__ import annotations

import threading
import time

import numpy as np
import pytest

from ecw.core.bootstrap import (
    Cancelled,
    fixed_threshold_cis,
    paired_bootstrap,
    roc_band,
)
from ecw.core.criteria import CriterionSpec
from ecw.core.roc import confusion_curve, partial_auc
from ecw.core.stability import threshold_stability

# 8 groups, only 2 positive: many grouped resamples lose the positive class.
GROUPS = np.repeat(np.arange(8), 25)
Y = np.isin(GROUPS, [0, 1]).astype(np.int8)
X = np.random.default_rng(0).normal(size=200) + Y


@pytest.mark.parametrize("form", ["upper", "inside"])
def test_stability_survives_resamples_without_a_class(form: str) -> None:
    r = threshold_stability(
        X,
        Y,
        form,
        CriterionSpec("youden"),
        B=100,
        seed=1,  # type: ignore[arg-type]
        groups=GROUPS,
    )
    assert r.n_failed > 0 and len(r.thresholds) == 100 - r.n_failed


def test_paired_bootstrap_survives() -> None:
    def pauc(s: np.ndarray, w: np.ndarray) -> float:
        return partial_auc(confusion_curve(s, Y, "upper", weights=w)).raw

    r = paired_bootstrap(pauc, Y, X, -X, B=100, seed=1, groups=GROUPS)
    assert r.n_failed > 0 and np.isfinite(r.ci).all()


def test_roc_band_reports_failures_and_never_crashes() -> None:
    b = roc_band(X, Y, "upper", B=100, seed=1, groups=GROUPS)
    assert b.n_failed > 0
    one_pos = np.array([1] + [0] * 9, dtype=np.int8)
    b2 = roc_band(np.arange(10.0), one_pos, "upper", B=20, seed=1, groups=np.arange(10))
    assert b2.n_failed >= 1 and b2.lower.shape == (101,)


def test_stability_and_band_are_cancellable_with_progress() -> None:
    ev = threading.Event()
    seen: list[float] = []
    ev.set()
    with pytest.raises(Cancelled):
        threshold_stability(X, Y, "upper", CriterionSpec("youden"), B=500, seed=1, cancel=ev)
    with pytest.raises(Cancelled):
        roc_band(X, Y, "upper", B=500, seed=1, cancel=ev)
    threshold_stability(X, Y, "upper", CriterionSpec("youden"), B=100, seed=1, progress=seen.append)
    assert seen[-1] == 1.0


@pytest.mark.perf
def test_band_stability_budget() -> None:
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 10_000).astype(np.int8)
    x = rng.normal(size=10_000) * np.where(y == 1, 0.5, 2.0)
    t = time.perf_counter()
    threshold_stability(x, y, "inside", CriterionSpec("youden"), B=200, seed=1)
    assert time.perf_counter() - t <= 2.0


def test_stability_text_with_infinite_thresholds() -> None:
    x = np.arange(30.0)
    y = np.array([0, 1] * 15, dtype=np.int8)
    r = threshold_stability(
        x, y, "upper", CriterionSpec("target_fpr", {"alpha": 0.01}), B=50, seed=1
    )
    assert "nan" not in r.text and "inf" not in r.text


def test_fixed_threshold_b200_is_a_prefix_of_b2000() -> None:
    pred = X > 0.5
    a = fixed_threshold_cis(pred, Y, B=200, seed=3)
    b = fixed_threshold_cis(pred, Y, B=2000, seed=3)
    for key in ("tpr", "fpr", "f1"):
        assert np.array_equal(a[key].samples, b[key].samples[:200]), key
