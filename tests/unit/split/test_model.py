"""M5-T01: split model and proportions (REQ-7.2-01 model half, REQ-7.1-07)."""

from __future__ import annotations

import json

import numpy as np
import pytest

from ecw.core.split import NotInThisVersion, SplitConfig, SplitMode, split


def test_defaults() -> None:
    c = SplitConfig()
    assert (c.mode, c.train, c.validation, c.test) == (SplitMode.STRATIFIED, 60, 20, 20)


def test_dividers_snap() -> None:
    c = SplitConfig.from_dividers(0.62, 0.81, seed=3)
    assert (c.train, c.validation, c.test, c.seed) == (60, 20, 20, 3)
    c2 = SplitConfig.from_dividers(0.674, 0.876)
    assert (c2.train, c2.validation, c2.test) == (65, 25, 10)


def test_typed_percentages_kept() -> None:
    c = SplitConfig(train=61, validation=19, test=20)
    assert (c.train, c.validation, c.test) == (61, 19, 20)


@pytest.mark.parametrize("parts", [(60, 20, 30), (100, 0, 0), (70, 40, -10)])
def test_invalid_proportions(parts: tuple[int, int, int]) -> None:
    with pytest.raises(ValueError, match="100|positive"):
        SplitConfig(train=parts[0], validation=parts[1], test=parts[2])


@pytest.mark.parametrize("mode", [SplitMode.TIME_ORDERED, SplitMode.MANUAL])
def test_v2_modes(mode: SplitMode) -> None:
    with pytest.raises(NotInThisVersion):
        split(SplitConfig(mode=mode), np.array([0, 1] * 50, dtype=np.int8))


def test_json_round_trip() -> None:
    c = SplitConfig(mode=SplitMode.GROUPED, train=70, validation=15, test=15, seed=9, k=None)
    assert SplitConfig.from_json(json.loads(json.dumps(c.to_json()))) == c


def test_assignment_type() -> None:
    r = split(SplitConfig(seed=1), np.array([0, 1] * 50, dtype=np.int8))
    assert r.assignment.dtype == np.int8 and set(np.unique(r.assignment)) == {0, 1, 2}
