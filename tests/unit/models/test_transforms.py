"""M6-T02: per-feature transforms (REQ-8.2-03)."""

from __future__ import annotations

import numpy as np
import pytest

from ecw.core.preprocess import Preprocessor, Transform

RNG = np.random.default_rng(1)
x = RNG.gamma(2.0, 3.0, 500)


def test_log() -> None:
    t = Transform.fit("log", x[:300], c=1.0)
    assert np.allclose(t.apply(x), np.log(x + 1.0))
    with pytest.raises(ValueError, match="log"):
        Transform.fit("log", x - 100, c=1.0)


def test_signed_sqrt() -> None:
    v = np.array([-4.0, 0.0, 9.0])
    assert Transform.fit("signed_sqrt", v).apply(v).tolist() == [-2.0, 0.0, 3.0]


def test_clip_uses_train_percentiles() -> None:
    t = Transform.fit("clip", x[:300], lo=1.0, hi=99.0)
    lo, hi = np.percentile(x[:300], [1.0, 99.0])
    assert t.params["low"] == lo and t.params["high"] == hi
    assert t.apply(np.array([-1e9, 1e9])).tolist() == [lo, hi]


def test_json_round_trip() -> None:
    for t in (
        Transform.fit("log", x, c=2.0),
        Transform.fit("clip", x, lo=5, hi=95),
        Transform.fit("signed_sqrt", x),
        Transform.identity(),
    ):
        assert Transform.from_json(t.to_json()) == t
        assert np.allclose(Transform.from_json(t.to_json()).apply(x), t.apply(x))


def test_transforms_apply_before_imputation_and_scaling() -> None:
    X = np.column_stack([x, x * 2])
    X[5, 0] = np.nan
    p = Preprocessor.fit(X[:300], ["a", "b"], transforms={"a": ("log", {"c": 1.0})})
    logged = np.log(X[:300, 0] + 1.0)
    assert p.medians[0] == pytest.approx(np.nanmedian(logged))
    filled = np.where(np.isnan(logged), np.nanmedian(logged), logged)
    assert p.means[0] == pytest.approx(filled.mean())


def test_log_out_of_domain_counts_present_values_only() -> None:
    """M9 (open from M6): values a log transform cannot take are counted for a note.

    Hand-counted: with c = 1, x + c <= 0 for x in {-1.0, -3.0} (x = -1 gives 0); NaN is
    already missing and not counted; the identity feature is never counted."""
    from ecw.core.preprocess import Transform, out_of_domain

    X = np.array(
        [[-1.0, -5.0], [-3.0, 2.0], [np.nan, -9.0], [0.5, 1.0], [-0.5, 0.0]], dtype=np.float64
    )
    tf = {"a": Transform("log", {"c": 1.0}), "b": Transform.identity()}
    assert out_of_domain(tf, X, ("a", "b")) == {"a": 2}
    assert out_of_domain(tf, X[3:], ("a", "b")) == {}


def test_log_out_of_domain_warning_text() -> None:
    from ecw.core.warnings import log_out_of_domain

    w = log_out_of_domain({"f1": 3, "f2": 1}, part="Validation")
    assert w is not None and w.key == "log_out_of_domain"
    assert w.text == (
        "On Validation, 3 values of f1 and 1 value of f2 are outside their log transform "
        "(x + c ≤ 0) and are treated as missing."
    )
    assert w.details == {"part": "Validation", "counts": {"f1": 3, "f2": 1}}
    assert log_out_of_domain({}, part="Validation") is None
    one = log_out_of_domain({"f1": 1}, part="Test")
    assert one is not None and one.text == (
        "On Test, 1 value of f1 is outside its log transform (x + c ≤ 0) and is treated as missing."
    )
