"""M6-T09: model threshold chosen on Validation and frozen (REQ-8-01, REQ-8.4-02)."""

from __future__ import annotations

import numpy as np
import pytest

from ecw.core.criteria import ConfusionPoints, CriterionSpec, choose
from ecw.core.deploy import to_deployable
from ecw.core.models.fitted import fit_and_freeze
from ecw.core.models.logistic import fit_logistic
from ecw.core.preprocess import Preprocessor
from ecw.core.roc import confusion_curve
from tests.unit.models.helpers import train_mask, xy

X, Y, NAMES = xy("D06")
TR = train_mask(len(Y), 0.6, seed=2)
VA = ~TR


@pytest.mark.parametrize(
    "spec",
    [
        CriterionSpec("youden"),
        CriterionSpec("target_fpr", {"alpha": 0.05}),
        CriterionSpec("min_cost", {"c_fp": 1.0, "c_fn": 3.0}),
    ],
)
def test_threshold_equals_criteria_choose(spec: CriterionSpec) -> None:
    fm = fit_and_freeze("logistic", X[TR], Y[TR], X[VA], Y[VA], NAMES, spec, seed=1)
    pre = Preprocessor.fit(X[TR], NAMES)
    fit = fit_logistic(pre.transform(X[TR]), Y[TR], C=fm.settings["C"], l1_ratio=0.0, seed=1)
    m = to_deployable(pre, fit.coef, fit.intercept)
    c = confusion_curve(m.score(X[VA]), Y[VA], "upper")
    k = choose(ConfusionPoints.from_curve(c), spec).index
    assert fm.model.threshold == c.thresholds[k]


def test_frozen() -> None:
    fm = fit_and_freeze(
        "logistic", X[TR], Y[TR], X[VA], Y[VA], NAMES, CriterionSpec("youden"), seed=1
    )
    with pytest.raises(AttributeError):
        fm.model.threshold = 0.0  # type: ignore[misc]
    assert fm.criterion == {"name": "youden", "params": {}}
    assert fm.seed == 1 and fm.split_version is None


def test_cv_threshold_on_pooled_out_of_fold_scores() -> None:
    pool = np.arange(len(Y))
    folds = [(pool[pool % 4 != f], pool[pool % 4 == f]) for f in range(4)]
    fm = fit_and_freeze(
        "logistic", X, Y, None, None, NAMES, CriterionSpec("youden"), seed=1, folds=folds
    )
    assert fm.refit_on == "train+validation" and np.isfinite(fm.model.threshold)
    assert fm.oof_scores is not None and len(fm.oof_scores) == len(Y)


def _sk_points(spec: CriterionSpec) -> tuple[float, np.ndarray, np.ndarray, int, int]:
    from sklearn.metrics import roc_curve

    fm = fit_and_freeze("logistic", X[TR], Y[TR], X[VA], Y[VA], NAMES, spec, seed=1)
    s = fm.model.score(X[VA])
    fpr, tpr, _ = roc_curve(Y[VA], s, drop_intermediate=False)
    p = s >= fm.model.threshold
    yv = Y[VA] == 1
    return float(p[yv].mean() - p[~yv].mean()), fpr, tpr, int(yv.sum()), int((~yv).sum())


def test_youden_threshold_matches_sklearn() -> None:
    """Independent oracle: the frozen threshold reaches scikit-learn's best TPR − FPR."""
    j, fpr, tpr, _, _ = _sk_points(CriterionSpec("youden"))
    assert abs(j - float(np.max(tpr - fpr))) < 1e-12


def test_target_fpr_threshold_matches_sklearn() -> None:
    spec = CriterionSpec("target_fpr", {"alpha": 0.05})
    fm = fit_and_freeze("logistic", X[TR], Y[TR], X[VA], Y[VA], NAMES, spec, seed=1)
    from sklearn.metrics import roc_curve

    s = fm.model.score(X[VA])
    fpr, tpr, _ = roc_curve(Y[VA], s, drop_intermediate=False)
    p = s >= fm.model.threshold
    yv = Y[VA] == 1
    assert p[~yv].mean() <= 0.05
    assert abs(p[yv].mean() - float(np.max(tpr[fpr <= 0.05]))) < 1e-12


def test_min_cost_threshold_matches_sklearn() -> None:
    spec = CriterionSpec("min_cost", {"c_fp": 1.0, "c_fn": 3.0})
    fm = fit_and_freeze("logistic", X[TR], Y[TR], X[VA], Y[VA], NAMES, spec, seed=1)
    from sklearn.metrics import roc_curve

    s = fm.model.score(X[VA])
    yv = Y[VA] == 1
    P, N = int(yv.sum()), int((~yv).sum())
    fpr, tpr, _ = roc_curve(Y[VA], s, drop_intermediate=False)
    best = float(np.min(1.0 * fpr * N + 3.0 * (1 - tpr) * P))
    best = min(best, 3.0 * P, 1.0 * N)  # predict nothing / everything
    p = s >= fm.model.threshold
    cost = 1.0 * p[~yv].sum() + 3.0 * (~p[yv]).sum()
    assert abs(cost - best) < 1e-9
