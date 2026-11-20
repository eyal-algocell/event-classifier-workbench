"""M3-T10: rule forms and exact rule text (REQ-5.1-01..04, REQ-5.2-01, REQ-10.3-03, E8)."""

from __future__ import annotations

import math

import numpy as np
from hypothesis import given
from hypothesis import strategies as st

from ecw.core.rules import BandRule, ThresholdRule

X = np.array([12.3, 12.35, 12.34, 12.4, np.nan])


def test_upper() -> None:
    r = ThresholdRule("upper", 12.35)
    assert r.predict(np.array([12.35, 12.34])).tolist() == [True, False]


def test_lower() -> None:
    assert ThresholdRule("lower", 1.0).predict(np.array([1.0, 1.1])).tolist() == [True, False]


def test_band_inside() -> None:
    r = BandRule("inside", 0.5, 2.1)
    assert r.predict(np.array([0.5, 2.1, 0.49, 2.11])).tolist() == [True, True, False, False]


def test_band_outside() -> None:
    r = BandRule("outside", 0.5, 2.1)
    assert r.predict(np.array([0.5, 2.1, 0.49, 2.11])).tolist() == [False, False, True, True]


def test_nan_is_never_positive() -> None:
    for rule in (
        ThresholdRule("upper", 0.0),
        ThresholdRule("lower", 0.0),
        BandRule("inside", -1, 1),
        BandRule("outside", -1, 1),
    ):
        assert rule.predict(np.array([np.nan])).tolist() == [False]


def test_text() -> None:
    assert (
        ThresholdRule("upper", 12.35, low=12.3, high=12.4).text("distance_m")
        == "distance_m ≥ 12.35"
    )
    assert ThresholdRule("lower", -0.75, low=-1, high=-0.5).text("x") == "x ≤ -0.75"
    assert BandRule("inside", 0.5, 2.1).text("road_angle_deg") == "0.5 ≤ road_angle_deg ≤ 2.1"
    assert BandRule("outside", -1.0, 1.0).text("x") == "x < -1 or x > 1"


def test_infinite_thresholds_read_in_words() -> None:
    assert ThresholdRule("upper", math.inf).text("x") == "never true"
    assert ThresholdRule("upper", -math.inf).text("x") == "always true"
    assert ThresholdRule("lower", -math.inf).text("x") == "never true"
    assert ThresholdRule("lower", math.inf).text("x") == "always true"


def test_from_data_uses_neighbouring_values() -> None:
    x = np.array([12.3, 12.4, 1e300, 9.9e299])
    r = ThresholdRule.from_data("upper", 12.35, x)
    assert (r.low, r.high) == (12.3, 12.4)
    assert r.text("d") == "d ≥ 12.35"
    big = ThresholdRule.from_data("upper", (1e300 + 9.9e299) / 2, x)
    assert big.text("d").startswith("d ≥ ") and "e+299" in big.text("d") or "e+300" in big.text("d")


@given(
    st.lists(st.floats(-1e9, 1e9, allow_nan=False), min_size=2, max_size=40, unique=True),
    st.integers(0, 38),
)
def test_printed_threshold_gives_identical_predictions(values: list[float], k: int) -> None:
    x = np.sort(np.array(values))
    k = k % (len(x) - 1)
    t = x[k] / 2 + x[k + 1] / 2
    if not x[k] < t < x[k + 1]:
        t = x[k + 1]
    for direction in ("upper", "lower"):
        rule = ThresholdRule.from_data(direction, t, x)  # type: ignore[arg-type]
        printed = float(rule.text("v").split(" ")[-1])
        reread = ThresholdRule(direction, printed)  # type: ignore[arg-type]
        assert np.array_equal(rule.predict(x), reread.predict(x))
