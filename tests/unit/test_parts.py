"""M5-T10: data part per screen (REQ-7-01, REQ-7.5-01..04, REQ-5.1-10 validation half)."""

from __future__ import annotations

import numpy as np
import pytest

from ecw.core.parts import Screen, TestLocked, resolve
from ecw.core.split import SplitConfig, split

Y = np.array([0, 1] * 50, dtype=np.int8)
S = split(SplitConfig(seed=1), Y)


def test_profile_all_rows() -> None:
    r = resolve(Screen.PROFILE, n_rows=100)
    assert r.fit.all() and r.label == "all data, descriptive only"


def test_single_feature_no_split() -> None:
    r = resolve(Screen.SINGLE_FEATURE, n_rows=100)
    assert r.fit.all() and r.warnings == ["in_sample"]
    band = resolve(Screen.SINGLE_FEATURE, n_rows=100, band=True)
    assert "unconfirmed_band" in band.notes


def test_single_feature_with_split() -> None:
    r = resolve(Screen.SINGLE_FEATURE, n_rows=100, split=S)
    assert np.array_equal(r.fit, S.mask(0))
    assert [name for name, _ in r.report] == ["Train", "Validation"]
    assert r.warnings == []


def test_models_parts() -> None:
    r = resolve(Screen.MODELS, n_rows=100, split=S)
    assert np.array_equal(r.fit, S.mask(0)) and np.array_equal(r.tune, S.mask(1))


@pytest.mark.parametrize("screen", [Screen.SINGLE_FEATURE, Screen.MODELS])
def test_test_part_is_locked(screen: Screen) -> None:
    with pytest.raises(TestLocked):
        resolve(screen, n_rows=100, split=S, part="test")
