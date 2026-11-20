"""M2-T10: V11 class imbalance, V12 highly correlated features (V11, V12)."""

from __future__ import annotations

import numpy as np
import pytest
from scipy import stats

from ecw.core.validate import Severity, pr_promoted, validate
from tests.unit.validate.helpers import table

RNG = np.random.default_rng(11)


def fmt(a: np.ndarray) -> list[str]:
    return [f"{v:.8f}" for v in a]


def test_v11_boundary() -> None:
    for n_pos, fires in ((49, True), (50, False)):
        lab = ["1"] * n_pos + ["0"] * (1000 - n_pos)
        t, m = table(lab, x=fmt(RNG.normal(size=1000)))
        v11 = validate(t, m).by_rule("V11")
        assert (v11 is not None) is fires
        if fires:
            assert v11.severity == Severity.INFO


@pytest.mark.parametrize(("prevalence", "promoted"), [(0.099, True), (0.10, False), (0.5, False)])
def test_pr_promoted(prevalence: float, promoted: bool) -> None:
    assert pr_promoted(prevalence) is promoted


def test_v12_pairs() -> None:
    n = 2000
    a = RNG.normal(size=n)
    b = a + RNG.normal(scale=0.1, size=n)  # Pearson ~0.995
    c = np.exp(RNG.normal(size=n) * 3)  # monotone partner below
    d = np.log(c) ** 3  # Spearman 1, Pearson well below 0.95
    e = RNG.normal(size=n)
    t, m = table(["1", "0"] * (n // 2), a=fmt(a), b=fmt(b), c=fmt(c), d=fmt(d), e=fmt(e))
    v12 = validate(t, m).by_rule("V12")
    assert v12 is not None and v12.severity == Severity.INFO
    pairs = {tuple(p["pair"]) for p in v12.details["pairs"]}
    assert ("a", "b") in pairs and ("c", "d") in pairs and len(pairs) == 2
    cd = next(p for p in v12.details["pairs"] if p["pair"] == ["c", "d"])
    assert abs(stats.pearsonr(c, d).statistic) < 0.95
    assert cd["spearman"] == pytest.approx(stats.spearmanr(c, d).statistic, abs=1e-9)
    ab = next(p for p in v12.details["pairs"] if p["pair"] == ["a", "b"])
    assert ab["pearson"] == pytest.approx(stats.pearsonr(a, b).statistic, abs=1e-9)


def test_v12_threshold_is_strict() -> None:
    # Construct |r| = 0.95 exactly: b = 0.95 a_std + sqrt(1 - 0.95^2) e_orth.
    n = 400
    a = RNG.normal(size=n)
    a = (a - a.mean()) / a.std()
    e = RNG.normal(size=n)
    e = e - a * (a @ e) / (a @ a)
    e = (e - e.mean()) / e.std()
    b = 0.95 * a + np.sqrt(1 - 0.95**2) * e
    t, m = table(
        ["1", "0"] * (n // 2), a=[repr(float(v)) for v in a], b=[repr(float(v)) for v in b]
    )
    assert m.features == ("a", "b")  # guard: the cells must parse as numbers
    report = validate(t, m)
    assert abs(stats.pearsonr(a, b).statistic - 0.95) < 1e-12
    v12 = report.by_rule("V12")
    assert v12 is None or all(
        p["pair"] != ["a", "b"] or p["spearman"] > 0.95 for p in v12.details["pairs"]
    )


def test_v12_uses_pairwise_complete_rows() -> None:
    n = 1000
    a = RNG.normal(size=n)
    b = a + RNG.normal(scale=0.05, size=n)
    a_cells, b_cells = fmt(a), fmt(b)
    for i in range(0, n, 10):
        a_cells[i] = ""
    t, m = table(["1", "0"] * (n // 2), a=a_cells, b=b_cells)
    v12 = validate(t, m).by_rule("V12")
    assert v12 is not None
    keep = np.array([i % 10 != 0 for i in range(n)])
    assert v12.details["pairs"][0]["pearson"] == pytest.approx(
        stats.pearsonr(a[keep], b[keep]).statistic, abs=1e-9
    )
