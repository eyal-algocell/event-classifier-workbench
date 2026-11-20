"""Regression tests for the M6 independent review findings."""

from __future__ import annotations

import math

import numpy as np
import pytest

from ecw.core.compare import verdict
from ecw.core.criteria import CriterionSpec
from ecw.core.export import export_definition
from ecw.core.export.python_snippet import generate as snippet
from ecw.core.models import fitted as fitted_mod
from ecw.core.models.fitted import fit_and_freeze
from ecw.core.models.tree import fit_tree_rules, tree_impurity
from ecw.core.models.tuning import tune_logistic
from ecw.core.preprocess import Preprocessor, Transform
from ecw.core.twofeature import two_feature_view
from tests.unit.models.helpers import train_mask, xy

YOUDEN = CriterionSpec("youden")


def _xor(n: int = 1500, seed: int = 3) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, 2))
    y = ((X[:, 0] * X[:, 1] > 0) ^ (rng.random(n) < 0.05)).astype(np.int8)
    return X, y


# 1. Two-feature boundary for models that are not a straight line in original units ----


def _assert_on_threshold(model: object, view: dict, names: list[str]) -> None:
    b = view["boundary"]
    assert b["kind"] == "contour"
    segs = np.array(b["segments"], dtype=float)
    assert segs.size > 0
    pts = segs.reshape(-1, 2)
    rows = np.tile(np.array([view["held_at_median"].get(n, 0.0) for n in names]), (len(pts), 1))
    rows[:, names.index(view["x"])] = pts[:, 0]
    rows[:, names.index(view["y"])] = pts[:, 1]
    s = model.score(rows)  # type: ignore[attr-defined]
    assert np.allclose(s, model.threshold, atol=1e-6)  # type: ignore[attr-defined]


def test_boundary_with_interactions_is_on_threshold() -> None:
    X, y = _xor()
    tr = train_mask(len(y), 0.6, seed=1)
    fm = fit_and_freeze(
        "logistic",
        X[tr],
        y[tr],
        X[~tr],
        y[~tr],
        ["a", "b"],
        YOUDEN,
        seed=0,
        settings={"C": 1.0},
        pre_opts={"pairs": "all"},
    )
    v = two_feature_view(fm.model, X[tr], y[tr], "a", "b", ["a", "b"])
    _assert_on_threshold(fm.model, v, ["a", "b"])


def test_boundary_with_clip_transform_is_not_empty() -> None:
    rng = np.random.default_rng(5)
    X = rng.uniform(100, 200, size=(800, 2))
    y = (X[:, 0] + X[:, 1] + rng.normal(0, 20, 800) > 300).astype(np.int8)
    tr = train_mask(len(y), 0.6, seed=2)
    pre = {"transforms": {"a": ("clip", {"lo": 1.0, "hi": 99.0})}}
    fm = fit_and_freeze(
        "logistic",
        X[tr],
        y[tr],
        X[~tr],
        y[~tr],
        ["a", "b"],
        YOUDEN,
        seed=0,
        settings={"C": 1.0},
        pre_opts=pre,
    )
    v = two_feature_view(fm.model, X[tr], y[tr], "a", "b", ["a", "b"])
    _assert_on_threshold(fm.model, v, ["a", "b"])


def test_two_feature_view_without_shared_rows_raises_clearly() -> None:
    X = np.array([[1.0, np.nan], [np.nan, 2.0], [3.0, np.nan]])
    y = np.array([0, 1, 0], dtype=np.int8)
    from ecw.core.rule_model import Condition, RuleModel

    rule = RuleModel([[Condition("a", ">", 1.0)]], ("a", "b"))
    with pytest.raises(ValueError, match="both features"):
        two_feature_view(rule, X, y, "a", "b", ["a", "b"])


# 2. Model warnings reach the fit result (E5, M6-T07) ----------------------------------


def test_fit_result_carries_perfect_separation() -> None:
    rng = np.random.default_rng(0)
    X = rng.normal(size=(200, 2))
    y = (X[:, 0] > 0).astype(np.int8)
    tr = train_mask(200, 0.6, seed=0)
    fm = fit_and_freeze(
        "logistic", X[tr], y[tr], X[~tr], y[~tr], ["a", "b"], YOUDEN, seed=0, settings={"C": 1.0}
    )
    assert "perfect_separation" in [w.key for w in fm.warnings]


def test_fit_result_carries_collinearity() -> None:
    rng = np.random.default_rng(1)
    a = rng.normal(size=400)
    X = np.column_stack([a, a + rng.normal(0, 0.01, 400), rng.normal(size=400)])
    y = (a + rng.normal(size=400) > 0).astype(np.int8)
    tr = train_mask(400, 0.6, seed=0)
    fm = fit_and_freeze("lda", X[tr], y[tr], X[~tr], y[~tr], ["a", "b", "c"], YOUDEN, seed=0)
    keys = [w.key for w in fm.warnings]
    assert any("collinear" in k for k in keys), keys


def test_fit_result_carries_not_converged(monkeypatch: pytest.MonkeyPatch) -> None:
    X, y, names = xy("D06", n=600)
    tr = train_mask(len(y), 0.6, seed=0)
    from ecw.core.models import logistic as lg

    monkeypatch.setattr(lg, "MAX_ITER", 1)  # a real ConvergenceWarning from scikit-learn
    fm = fit_and_freeze(
        "logistic", X[tr], y[tr], X[~tr], y[~tr], names, YOUDEN, seed=0, settings={"C": 1.0}
    )
    assert "not_converged" in [w.key for w in fm.warnings]


# 3. C tuning uses the fit's class_weight ----------------------------------------------


def test_tuning_receives_class_weight(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[object] = []
    real = fitted_mod.tune_logistic

    def spy(*a: object, **k: object) -> object:
        seen.append(k.get("class_weight"))
        return real(*a, **k)  # type: ignore[arg-type]

    monkeypatch.setattr(fitted_mod, "tune_logistic", spy)
    X, y, names = xy("D06", n=600)
    tr = train_mask(len(y), 0.6, seed=0)
    fit_and_freeze(
        "logistic",
        X[tr],
        y[tr],
        X[~tr],
        y[~tr],
        names,
        YOUDEN,
        seed=0,
        settings={"class_weight": "balanced"},
    )
    assert seen == ["balanced"]


# 4. All-NaN Train column ----------------------------------------------------------------


def test_tree_with_all_nan_column_exports() -> None:
    rng = np.random.default_rng(2)
    X = np.column_stack([rng.normal(size=100), np.full(100, np.nan)])
    y = (X[:, 0] > 0).astype(np.int8)
    fit = fit_tree_rules(X, y, ["a", "b"], depth=2, seed=0)
    assert all(math.isfinite(v) for v in fit.rules.impute.values())
    d = export_definition(fit.rules)
    ns: dict[str, object] = {}
    exec(snippet(d), ns)  # noqa: S102 - generated code under test
    assert d["model"] is not None


def test_clip_on_all_nan_column_raises_clearly() -> None:
    with pytest.raises(ValueError, match="no Train values"):
        Transform.fit("clip", np.full(10, np.nan))


# Minor findings -----------------------------------------------------------------------


def test_cv_tuning_fits_preprocessing_per_fold(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each fold's held-out rows must not shape the preprocessing they are scored with."""
    sizes: list[int] = []
    real = Preprocessor.fit.__func__  # type: ignore[attr-defined]

    def spy(cls: type, X: np.ndarray, *a: object, **k: object) -> Preprocessor:
        sizes.append(len(X))
        return real(cls, X, *a, **k)  # type: ignore[no-any-return]

    monkeypatch.setattr(Preprocessor, "fit", classmethod(spy))
    X, y, names = xy("D06", n=500)
    idx = np.arange(500)
    folds = [(idx[idx % 5 != k], idx[idx % 5 == k]) for k in range(5)]
    fit_and_freeze("logistic", X, y, None, None, names, YOUDEN, seed=0, folds=folds)
    # 5 fold-only Preprocessors for C tuning + 5 for the out-of-fold threshold, then the
    # final refit on all 500 rows; before the fix tuning used one fitted on all 500 rows.
    assert sizes == [400] * 10 + [500]


def test_log_zero_is_treated_like_out_of_domain() -> None:
    t = Transform.fit("log", np.array([1.0, 2.0, 3.0]))
    out = t.apply(np.array([-1.0, 0.0, 1.0]))
    assert math.isnan(out[0]) and math.isnan(out[1]) and out[2] == 0.0


def test_unfrozen_linear_model_export_raises_clearly() -> None:
    X, y, names = xy("D06", n=400)
    tr = train_mask(len(y), 0.6, seed=0)
    fm = fit_and_freeze(
        "logistic", X[tr], y[tr], X[~tr], y[~tr], names, YOUDEN, seed=0, settings={"C": 1.0}
    )
    from dataclasses import replace

    with pytest.raises(ValueError, match="threshold"):
        export_definition(replace(fm.model, threshold=float("nan")))


def test_verdict_never_says_zero_more() -> None:
    s = verdict(0.004, (0.001, 0.007), 3)
    assert " 0 more" not in s and "fewer than 1 more true event per 100" in s


def test_tuning_with_single_class_validation_raises_clearly() -> None:
    rng = np.random.default_rng(0)
    Z = rng.normal(size=(100, 2))
    y = (Z[:, 0] > 0).astype(np.int8)
    with pytest.raises(ValueError, match="both classes"):
        tune_logistic(Z, y, Z[:10], np.zeros(10, dtype=np.int8), seed=0)


# Tree: min_leaf and class_weight on both paths ------------------------------------------


def _wgini(p: float, q: float) -> float:
    n = p + q
    return 0.0 if n == 0 else n - (p * p + q * q) / n


@pytest.mark.parametrize("min_leaf", [5, 0.1])
def test_depth2_respects_min_leaf(min_leaf: float) -> None:
    X, y = _xor(300, seed=7)
    fit = fit_tree_rules(X, y, ["a", "b"], depth=2, min_leaf=min_leaf, seed=0)
    m = min_leaf if isinstance(min_leaf, int) else math.ceil(min_leaf * len(y))
    from ecw.core.rule_model import RuleModel

    for conds in fit.partition:
        assert RuleModel([conds], ("a", "b")).predict(X).sum() >= m


def test_depth3_passes_min_leaf_and_class_weight_to_cart() -> None:
    from sklearn.tree import DecisionTreeClassifier

    X, y = _xor(400, seed=8)
    y[:300] = 0  # imbalanced
    fit = fit_tree_rules(X, y, ["a", "b"], depth=3, min_leaf=7, class_weight="balanced", seed=0)
    ref = DecisionTreeClassifier(
        max_depth=3, min_samples_leaf=7, class_weight="balanced", random_state=0
    ).fit(X, y)
    assert len(fit.partition) == ref.get_n_leaves()
    assert np.array_equal(fit.rules.predict(X), ref.predict(X) == 1)


def test_depth2_balanced_weights_change_leaf_classes() -> None:
    rng = np.random.default_rng(4)
    X = rng.normal(size=(500, 2))
    y = ((X[:, 0] > 0.8) & (rng.random(500) < 0.4)).astype(np.int8)
    plain = fit_tree_rules(X, y, ["a", "b"], depth=2, seed=0)
    bal = fit_tree_rules(X, y, ["a", "b"], depth=2, class_weight="balanced", seed=0)
    assert bal.rules.predict(X).sum() > plain.rules.predict(X).sum()
    assert tree_impurity(plain, X, y) >= 0
