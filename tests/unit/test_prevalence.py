"""M3-T18: deployment prevalence (REQ-5.2-06, REQ-6.4-05, REQ-6.3-16)."""

from __future__ import annotations

from fractions import Fraction as F

import pytest

from ecw.core.metrics import adjust_for_prevalence, prevalence_mismatch


def test_adjust_formula() -> None:
    r = adjust_for_prevalence(tp=91, fp=23, fn=9, tn=977, prevalence=0.01)
    tpr, fpr, pi = F(91, 100), F(23, 1000), F(1, 100)
    precision = pi * tpr / (pi * tpr + (1 - pi) * fpr)
    npv = (1 - pi) * (1 - fpr) / ((1 - pi) * (1 - fpr) + pi * (1 - tpr))
    assert r["deployment"]["precision"] == pytest.approx(float(precision), abs=1e-15)
    assert r["deployment"]["npv"] == pytest.approx(float(npv), abs=1e-15)
    assert r["in_data"]["precision"] == pytest.approx(91 / 114, abs=1e-15)
    assert r["in_data"]["npv"] == pytest.approx(977 / 986, abs=1e-15)
    assert r["prevalence_deployment"] == 0.01
    assert r["prevalence_data"] == pytest.approx(100 / 1100)


def test_data_prevalence_reproduces_in_data_values() -> None:
    r = adjust_for_prevalence(tp=91, fp=23, fn=9, tn=977, prevalence=100 / 1100)
    assert r["deployment"]["precision"] == pytest.approx(r["in_data"]["precision"], abs=1e-12)
    assert r["deployment"]["npv"] == pytest.approx(r["in_data"]["npv"], abs=1e-12)


@pytest.mark.parametrize("bad", [0.0, 1.0, -0.1, 1.5])
def test_prevalence_bounds(bad: float) -> None:
    with pytest.raises(ValueError, match="prevalence"):
        adjust_for_prevalence(tp=1, fp=1, fn=1, tn=1, prevalence=bad)


def test_mismatch_factor() -> None:
    assert prevalence_mismatch(0.15, 0.05) is True
    assert prevalence_mismatch(0.15, 0.08) is False
    assert prevalence_mismatch(0.05, 0.15) is True
    assert prevalence_mismatch(0.10, 0.20) is False  # exactly 2: not more than a factor of 2
