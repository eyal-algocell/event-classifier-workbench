"""M3-T08: number formatting, "your data now" lines, event sentences
(REQ-6.1-02, REQ-5.4-05, REQ-10.3-03)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from ecw.core.catalog import your_data
from ecw.core.format import (
    format_ci,
    format_count,
    format_rate,
    format_threshold,
    operating_point_sentence,
)

CASES = json.loads(
    (Path(__file__).resolve().parents[1] / "fixtures" / "format_cases.json").read_text("utf-8")
)


def _v(x: float | None) -> float:
    return math.nan if x is None else x


@pytest.mark.parametrize("case", CASES["rate"], ids=lambda c: str(c["value"]))
def test_format_rate(case: dict) -> None:  # type: ignore[type-arg]
    assert format_rate(_v(case["value"]), "guided") == case["guided"]
    assert format_rate(_v(case["value"]), "expert") == case["expert"]


@pytest.mark.parametrize("case", CASES["ci"])
def test_format_ci(case: dict) -> None:  # type: ignore[type-arg]
    lo, hi = _v(case["low"]), _v(case["high"])
    assert format_ci(lo, hi, "guided") == case["guided"]
    assert format_ci(lo, hi, "expert") == case["expert"]


@pytest.mark.parametrize("case", CASES["count"])
def test_format_count(case: dict) -> None:  # type: ignore[type-arg]
    assert format_count(case["value"]) == case["text"]


@pytest.mark.parametrize("case", CASES["threshold"], ids=lambda c: c["text"])
def test_format_threshold(case: dict) -> None:  # type: ignore[type-arg]
    text = format_threshold(_v(case["value"]), _v(case["low"]), _v(case["high"]))
    assert text == case["text"]
    if case["value"] is not None:
        assert case["low"] < float(text) < case["high"]


def test_format_cases() -> None:
    """Anchor for REQ-10.3-03: every vector above is exercised."""
    assert {"rate", "ci", "count", "threshold"} <= set(CASES)


def test_your_data_tpr() -> None:
    line, sentence = your_data("tpr", tp=91, fp=23, fn=9, tn=977, mode="guided")
    assert line == "91 / (91 + 9) = 91.0%"
    assert sentence == "91 of 100 true events are caught"


def test_your_data_precision_expert() -> None:
    line, sentence = your_data("precision", tp=91, fp=23, fn=9, tn=977, mode="expert")
    assert line == "91 / (91 + 23) = 0.798"
    assert sentence == "91 of the 114 events called true are true"


def test_your_data_fpr_large_counts() -> None:
    line, sentence = your_data("fpr", tp=10, fp=1234, fn=0, tn=8766, mode="guided")
    assert line == "1,234 / (1,234 + 8,766) = 12.3%"
    assert sentence == "1,234 of 10,000 false events are flagged as true"


def test_undefined_metric_message() -> None:
    line, sentence = your_data("precision", tp=0, fp=0, fn=5, tn=5, mode="guided")
    assert line == "0 / (0 + 0) = —"
    assert sentence == "not defined here: no events were classified true"
    _, npv = your_data("npv", tp=5, fp=5, fn=0, tn=0, mode="guided")
    assert npv == "not defined here: no events were classified false"


def test_operating_point_sentence() -> None:
    assert operating_point_sentence(tpr=0.91, fpr=0.023) == (
        "At this threshold, out of 1,000 false events, 23 are flagged as true; "
        "out of 100 true events, 91 are caught."
    )


def test_operating_point_sentence_rounds_and_singular() -> None:
    assert operating_point_sentence(tpr=0.014, fpr=0.0011) == (
        "At this threshold, out of 1,000 false events, 1 is flagged as true; "
        "out of 100 true events, 1 is caught."
    )
