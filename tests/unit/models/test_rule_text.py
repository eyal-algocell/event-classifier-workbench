"""M6-T12: rule text (REQ-8.5-03)."""

from __future__ import annotations

from ecw.core.rule_model import Condition, RuleModel


def test_spec_example_text() -> None:
    r = RuleModel(
        [[Condition("distance_m", "<", 18.2), Condition("road_angle_deg", ">", 2.1)]],
        features=("distance_m", "road_angle_deg"),
    )
    assert r.text() == "IF distance_m < 18.2 AND road_angle_deg > 2.1 THEN true"


def test_or_uses_parentheses() -> None:
    r = RuleModel(
        [[Condition("a", "<", 1.0), Condition("b", ">", 2.0)], [Condition("c", ">=", 3.0)]],
        features=("a", "b", "c"),
    )
    assert r.text() == "IF (a < 1 AND b > 2) OR (c ≥ 3) THEN true"


def test_parse_round_trip() -> None:
    r = RuleModel(
        [[Condition("a", "<=", 1.25), Condition("b", ">", -2.0)], [Condition("c", ">=", 3.0)]],
        features=("a", "b", "c"),
    )
    assert RuleModel.parse(r.text(), features=("a", "b", "c")) == r
