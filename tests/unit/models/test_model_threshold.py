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
