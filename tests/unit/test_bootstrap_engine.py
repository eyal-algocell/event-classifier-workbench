"""M4-T05: bootstrap engine (REQ-9.1-04 engine, REQ-9.1-07, REQ-9.1-08, P11)."""

from __future__ import annotations

import threading

import numpy as np
import pytest

from ecw.core.bootstrap import Cancelled, bootstrap, resample_weights
from ecw.core.roc import auc, confusion_curve
from tests.helpers.datasets import random_binary

X, Y = random_binary(300, ties=True, seed=11)


def auc_w(w: np.ndarray) -> float:
    return auc(confusion_curve(X, Y, "upper", weights=w))


def test_weighted_curve_equals_repeated_rows() -> None:
    rng = np.random.default_rng(0)
    w = rng.integers(0, 4, len(X))
    w[np.flatnonzero(Y == 1)[0]] += 1
    w[np.flatnonzero(Y == 0)[0]] += 1
    idx = np.repeat(np.arange(len(X)), w)
    a = confusion_curve(X, Y, "upper", weights=w)
    b = confusion_curve(X[idx], Y[idx], "upper")
    assert abs(auc(a) - auc(b)) <= 1e-12
    assert (a.P, a.N) == (b.P, b.N)


def test_stratified_resamples_keep_class_counts() -> None:
    for w in resample_weights(Y, B=50, seed=3):
        assert w[Y == 1].sum() == (Y == 1).sum() and w[Y == 0].sum() == (Y == 0).sum()


def test_grouped_resampling() -> None:
    groups = np.repeat(np.arange(40), 300 // 40 + 1)[:300]
    for w in resample_weights(Y, groups=groups, B=30, seed=4):
        for g in np.unique(groups):
            assert len(np.unique(w[groups == g])) == 1  # whole groups drawn together
        assert w.sum() > 0


def test_weights_match_index_resample() -> None:
    w = next(iter(resample_weights(Y, B=1, seed=9)))
    idx = np.repeat(np.arange(len(X)), w)
    assert abs(auc_w(w) - auc(confusion_curve(X[idx], Y[idx], "upper"))) <= 1e-12


def test_seed_determinism_p11() -> None:
    a = bootstrap(auc_w, Y, B=50, seed=7)
    b = bootstrap(auc_w, Y, B=50, seed=7)
    c = bootstrap(auc_w, Y, B=50, seed=8)
    assert np.array_equal(a.samples, b.samples) and not np.array_equal(a.samples, c.samples)


def test_estimate_is_full_data_statistic() -> None:
    r = bootstrap(auc_w, Y, B=20, seed=1)
    assert r.estimate == auc(confusion_curve(X, Y, "upper"))


def test_cancel_and_progress() -> None:
    ev = threading.Event()
    seen: list[float] = []

    def stat(w: np.ndarray) -> float:
        if len(seen) > 3:
            ev.set()
        return auc_w(w)

    with pytest.raises(Cancelled):
        bootstrap(stat, Y, B=2000, seed=1, cancel=ev, progress=seen.append, batch=10)
    done: list[float] = []
    bootstrap(auc_w, Y, B=40, seed=1, progress=done.append, batch=10)
    assert done[-1] == 1.0 and done == sorted(done)


def test_widened_flag_when_percentile_misses_estimate() -> None:
    # A statistic whose resample distribution sits entirely above its full-data value.
    def biased(w: np.ndarray) -> float:
        return 1.0 if not np.all(w == 1) else 0.0

    r = bootstrap(biased, Y, B=50, seed=2)
    assert r.widened and r.ci[0] <= r.estimate <= r.ci[1]
