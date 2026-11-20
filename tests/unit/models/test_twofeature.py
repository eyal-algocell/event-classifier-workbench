"""M6-T21: two-feature view data and manual boundaries (REQ-8.7-01..03)."""

from __future__ import annotations

import numpy as np

from ecw.core.criteria import CriterionSpec
from ecw.core.models.fitted import fit_and_freeze
from ecw.core.rule_model import Condition, RuleModel
from ecw.core.twofeature import DENSITY_ABOVE, manual_line, manual_rule, two_feature_view
from tests.unit.models.helpers import train_mask, xy

X, Y, NAMES = xy("D07")
TR = train_mask(len(Y), 0.6, seed=8)
FM = fit_and_freeze(
    "logistic", X[TR], Y[TR], X[~TR], Y[~TR], NAMES, CriterionSpec("youden"), seed=1
)


def test_boundary_on_threshold() -> None:
    v = two_feature_view(FM.model, X[TR], Y[TR], "f1", "f2", NAMES)
    (x0, y0), (x1, y1) = v["boundary"]["segment"]
    pts = np.array([[x0, y0], [x1, y1]])
    assert np.allclose(FM.model.score(pts), FM.model.threshold, atol=1e-9)
    assert v["points"] is not None and v["density"] is None


def test_rule_regions_match_predictions() -> None:
    rule = RuleModel([[Condition("f1", ">", 0.5), Condition("f2", "<", 1.0)]], ("f1", "f2"))
    v = two_feature_view(rule, X[TR], Y[TR], "f1", "f2", NAMES)
    gx = np.linspace(v["x_range"][0], v["x_range"][1], 50)
    gy = np.linspace(v["y_range"][0], v["y_range"][1], 50)
    G = np.array([[a, b] for a in gx for b in gy])
    in_rect = np.zeros(len(G), dtype=bool)
    for (xa, xb), (ya, yb) in v["boundary"]["rectangles"]:
        in_rect |= (G[:, 0] > xa) & (G[:, 0] <= xb) & (G[:, 1] >= ya) & (G[:, 1] < yb)
    agree = (in_rect == rule.predict(G)).mean()
    assert agree >= 0.99


def test_other_features_held_at_median() -> None:
    X6, y6, n6 = xy("D06")
    fm = fit_and_freeze("logistic", X6, y6, X6, y6, n6, CriterionSpec("youden"), seed=1)
    v = two_feature_view(fm.model, X6, y6, "f1", "f2", n6)
    assert v["held_at_median"] == {"f3": float(np.median(X6[:, 2]))}


def test_density_above_5000() -> None:
    X17, y17, n17 = xy("D17")
    rule = RuleModel([[Condition(n17[0], ">", 3.0)]], tuple(n17))
    v = two_feature_view(rule, X17, y17, n17[0], n17[1], n17)
    assert len(y17) > DENSITY_ABOVE and v["points"] is None
    assert np.asarray(v["density"]["pos"]).shape == (64, 64) and v["density"]["levels"]


def test_manual_line_model() -> None:
    m = manual_line((0.0, -1.0), (2.0, 3.0), positive_side=(5.0, 0.0), features=("f1", "f2"))
    pts = np.array([[0.0, -1.0], [2.0, 3.0]])
    assert np.allclose(m.score(pts), m.threshold, atol=1e-12)
    assert m.predict(np.array([[5.0, 0.0]]))[0] and not m.predict(np.array([[-5.0, 0.0]]))[0]


def test_manual_rule_model() -> None:
    r = manual_rule("f1", ">=", 0.3, "f2", "<", 0.7, combine="AND")
    assert r.text() == "IF f1 ≥ 0.3 AND f2 < 0.7 THEN true"
