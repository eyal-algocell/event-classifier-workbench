"""M2 review: ingestion and validation at large sizes stay interactive (spec §15)."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pytest

from ecw.core.io import read_table
from ecw.core.mapping import infer_mapping
from ecw.core.validate import validate

pytestmark = pytest.mark.perf


@pytest.fixture(scope="module")
def big_csv(tmp_path_factory: pytest.TempPathFactory) -> Path:
    rng = np.random.default_rng(0)
    n, k = 200_000, 40
    x = rng.normal(size=(n, k))
    x[rng.random((n, k)) < 0.01] = np.nan
    y = rng.integers(0, 2, n)
    p = tmp_path_factory.mktemp("perf") / "big.csv"
    with p.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(",".join(f"f{i}" for i in range(k)) + ",label\n")
        for row, lab in zip(x, y, strict=True):
            fh.write(",".join("" if np.isnan(v) else f"{v:.5f}" for v in row) + f",{lab}\n")
    return p


def test_infer_and_validate_200k_by_40(big_csv: Path) -> None:
    t = read_table(big_csv)
    start = time.perf_counter()
    m = infer_mapping(t)
    report = validate(t, m)
    elapsed = time.perf_counter() - start
    assert report.analysis_allowed
    assert elapsed < 15.0, f"infer_mapping + validate took {elapsed:.1f} s"


def test_spearman_100k_by_40_with_missing() -> None:
    from ecw.core.correlate import pairwise_spearman

    rng = np.random.default_rng(1)
    x = rng.normal(size=(100_000, 40))
    x[rng.random(x.shape) < 0.01] = np.nan
    start = time.perf_counter()
    pairwise_spearman(x)
    assert time.perf_counter() - start < 2.0
