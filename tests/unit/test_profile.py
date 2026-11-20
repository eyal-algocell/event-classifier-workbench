"""M2-T12: profile statistics (REQ-4-13, REQ-4-14)."""

from __future__ import annotations

import numpy as np
import pytest

from ecw.core.dataset import HandlingChoices, prepare
from ecw.core.profile import DATA_PART_LABEL, feature_table, sort_rows, summary
from tests.unit.validate.helpers import table


def test_summary() -> None:
    labels = ["1", "0", "0", "1", "0", "0", "0", "1"]
    x = ["1", "2", "", "4", "5", "6", "7", "8"]
    z = ["1", "1", "1", "NaN", "2", "", "3", "4"]
    t, m = table(labels, x=x, z=z)
    s = summary(prepare(t, m, HandlingChoices()))
    assert (s.rows, s.features, s.n_pos, s.n_neg) == (8, 2, 3, 5)
    assert s.ratio == "3 : 5"
    assert s.prevalence == pytest.approx(3 / 8)
    assert s.missing_total == 3
    assert s.data_part == DATA_PART_LABEL == "all data, descriptive only"


def test_feature_table_vs_numpy() -> None:
    rng = np.random.default_rng(5)
    n = 300
    x = rng.normal(2, 3, n)
    cells = [repr(float(v)) for v in x]
    for i in range(0, n, 30):
        cells[i] = ""
    t, m = table(["1", "0"] * (n // 2), x=cells)
    row = feature_table(prepare(t, m, HandlingChoices()), excluded=set())[0]
    present = np.array([v for i, v in enumerate(x) if i % 30])
    assert row["feature"] == "x"
    for key, expected in [
        ("min", present.min()),
        ("max", present.max()),
        ("mean", present.mean()),
        ("median", np.median(present)),
        ("std", present.std(ddof=1)),
    ]:
        assert row[key] == pytest.approx(expected, rel=1e-12, abs=1e-12), key
    assert row["missing_pct"] == pytest.approx(100 * 10 / n)
    assert row["unique"] == len(np.unique(present))
    assert row["excluded"] is False


def test_all_missing_feature_row() -> None:
    t, m = table(["1", "0"] * 20, x=[f"{i}" for i in range(40)], z=[""] * 40)
    m = m.with_role("z", m.roles["x"])  # force z to be a feature
    rows = {r["feature"]: r for r in feature_table(prepare(t, m, HandlingChoices()), set())}
    assert rows["z"]["missing_pct"] == 100.0
    assert rows["z"]["mean"] is None and rows["z"]["unique"] == 0


def test_sort_by_auc_with_excluded_last() -> None:
    rows = [
        {"feature": "a", "auc": 0.6, "excluded": False},
        {"feature": "b", "auc": None, "excluded": False},
        {"feature": "c", "auc": 0.9, "excluded": False},
        {"feature": "d", "auc": 0.99, "excluded": True},
    ]
    assert [r["feature"] for r in sort_rows(rows)] == ["c", "a", "b", "d"]
