"""M12-T01: engine performance budgets (REQ-15-02..05, REQ-14.1-08; spec §15).

pytest-benchmark, best of 5 rounds, at 10,000 rows × 40 features (D17 generated at that
size). The perf session saves each run as a JSON artifact and compares it with the
previous saved run: a slowdown of more than 25% fails (noxfile `perf`).

Budgets: ranking ≤ 1 s; logistic regression fit (with C tuned on Validation, as the app
fits, on all 40 features) ≤ 2 s; rule search over all pairs ≤ 30 s; bootstrap B = 200
≤ 2 s and B = 2,000 ≤ 20 s (the stability panel's full computation: the fixed-threshold
intervals, curve intervals, threshold stability and the ROC band).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
import pytest
from numpy.typing import NDArray

from ecw.core.bootstrap import curve_cis, fixed_threshold_cis, roc_band
from ecw.core.criteria import CriterionSpec
from ecw.core.dataset import HandlingChoices, prepare
from ecw.core.io import RawTable, SourceInfo
from ecw.core.mapping import infer_mapping
from ecw.core.models.fitted import fit_and_freeze
from ecw.core.ranking import rank_features
from ecw.core.rulesearch import search_pairs
from ecw.core.stability import threshold_stability
from ecw.synth import generate

pytestmark = pytest.mark.perf

ROWS = 10_000
SEED = 20261120
ROUNDS = 5  # best of 5


@pytest.fixture(scope="module")
def d17() -> tuple[NDArray[np.float64], NDArray[np.int8], list[str], Any]:
    frame = generate("D17", n=ROWS, seed=SEED).frame
    names = [c for c in frame.columns if c != "label"]
    assert len(names) == 40
    text = frame.astype(str).replace("nan", "")
    table = RawTable(tuple(text.columns), text, np.arange(2, ROWS + 2), SourceInfo("D17", "0", 0))
    ds = prepare(table, infer_mapping(table), HandlingChoices())
    X = frame[names].to_numpy(dtype=np.float64)
    y = frame["label"].to_numpy(dtype=np.int8)
    return X, y, names, ds


def _cases(
    d: tuple[NDArray[np.float64], NDArray[np.int8], list[str], Any],
) -> dict[str, tuple[Callable[[], object], float]]:
    X, y, names, ds = d
    rng = np.random.default_rng(SEED)
    part = rng.permutation(len(y))
    tr, va = part[: int(0.6 * len(y))], part[int(0.6 * len(y)) : int(0.8 * len(y))]
    best = rank_features(ds)[0]["feature"]
    x1 = X[:, names.index(best)]
    keep = ~np.isnan(x1)
    xb, yb = x1[keep], y[keep]
    pred = xb >= np.median(xb)  # a fixed operating point for the count-metric intervals

    def panel(B: int) -> Callable[[], object]:
        def run() -> None:
            fixed_threshold_cis(pred, yb, B=B, seed=1)
            curve_cis(xb, yb, "upper", B=B, seed=1, target_fpr=0.1)
            threshold_stability(xb, yb, "upper", CriterionSpec("youden"), B=B, seed=1)
            roc_band(xb, yb, "upper", B=B, seed=1)

        return run

    return {
        "ranking": (lambda: rank_features(ds), 1.0),
        "logistic_40": (
            lambda: fit_and_freeze(
                "logistic",
                X[tr],
                y[tr],
                X[va],
                y[va],
                names,
                CriterionSpec("youden"),
                seed=SEED,
            ),  # fmt: skip
            2.0,
        ),
        "rule_search": (
            lambda: search_pairs(X, y, None, None, names, CriterionSpec("youden")),
            30.0,
        ),
        "bootstrap_200": (panel(200), 2.0),
        "bootstrap_2000": (panel(2000), 20.0),
    }


@pytest.mark.parametrize(
    "case", ["ranking", "logistic_40", "rule_search", "bootstrap_200", "bootstrap_2000"]
)
def test_engine_budgets(benchmark: Any, d17: Any, case: str) -> None:
    fn, budget = _cases(d17)[case]
    benchmark.group = "engine budgets"
    benchmark.extra_info["budget_s"] = budget
    benchmark.pedantic(fn, rounds=ROUNDS, iterations=1, warmup_rounds=0)
    best = benchmark.stats.stats.min
    assert best <= budget, f"{case}: best of {ROUNDS} took {best:.2f} s, budget {budget} s"
