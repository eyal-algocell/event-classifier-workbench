"""M11-T02: state predicates (REQ-13.1-04, SPEC_NOTES N52).

Steps and checkpoints are checked with declarative predicates over a read-only view of
the session. Expected values here are written out by hand from the view dict below.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import pytest
import yaml

import ecw.tutorials.predicates as predicates_module
from ecw.tutorials.loader import Answer, Predicate, TutorialError, load_tutorial
from ecw.tutorials.predicates import UnknownPath, check_answer, check_path, evaluate, resolve

VIEW: dict[str, Any] = {
    "ranking": [{"feature": "f_d30", "auc": 0.983}, {"feature": "f_d20", "auc": 0.924}],
    "threshold": {"criterion": "youden", "value": 1.46, "metrics": {"fpr": 0.0712, "tpr": 0.891}},
    "split": {"confirmed": False},
    "test_log": {"count": 1},
    "models": [{"name": "m1", "family": "logistic"}, {"name": "m2", "family": "tree"}],
    "findings": {"unresolved": 3},
}


def P(**kw: Any) -> Predicate:
    return Predicate.model_validate(kw)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("ranking[0].feature", "f_d30"),
        ("ranking[-1].auc", 0.924),
        ("threshold.criterion", "youden"),
        ("threshold.metrics.fpr", 0.0712),
        ("split.confirmed", False),
        ("test_log.count", 1),
        ("models[-1].family", "tree"),
        ("findings.unresolved", 3),
    ],
)
def test_paths_resolve(path: str, value: Any) -> None:
    assert resolve(VIEW, path) == value


def test_missing_values_resolve_to_none() -> None:
    assert resolve(VIEW, "ranking[5].feature") is None
    assert resolve({"threshold": None}, "threshold.metrics.fpr") is None
    assert resolve({}, "models[0].family") is None


@pytest.mark.parametrize(
    ("pred", "ok"),
    [
        (dict(path="threshold.criterion", equals="youden"), True),
        (dict(path="threshold.criterion", equals="target_fpr"), False),
        (dict(path="threshold.metrics.fpr", approx=0.07, tol=0.002), True),
        (dict(path="threshold.metrics.fpr", approx=0.07, tol=0.001), False),
        (dict(path="models[-1].family", **{"in": ["tree", "logistic"]}), True),
        (dict(path="models[-1].family", **{"in": ["logistic"]}), False),
        (dict(path="models[0].family", exists=True), True),
        (dict(path="models[2].family", exists=True), False),
        (dict(path="models[2].family", exists=False), True),
        (dict(path="test_log.count", gte=1), True),
        (dict(path="test_log.count", gte=2), False),
        (dict(path="findings.unresolved", lte=0), False),
        (dict(path="findings.unresolved", lte=3), True),
        (dict(path="split.confirmed", equals=False), True),
    ],
)
def test_operators(pred: dict[str, Any], ok: bool) -> None:
    assert evaluate(P(**pred), VIEW) is ok


def test_numeric_operators_are_false_on_a_missing_value() -> None:
    for kw in (dict(gte=0), dict(lte=10), dict(approx=0.0, tol=1.0)):
        assert evaluate(P(path="models[4].family", **kw), VIEW) is False


def test_equals_does_not_confuse_booleans_and_numbers() -> None:
    assert evaluate(P(path="test_log.count", equals=True), VIEW) is False
    assert evaluate(P(path="split.confirmed", equals=0), VIEW) is False


@pytest.mark.parametrize(
    ("answer", "text", "ok"),
    [
        ({"path": "ranking[0].feature"}, "f_d30", True),
        ({"path": "ranking[0].feature"}, "  F_D30 ", True),  # what the user typed
        ({"path": "ranking[0].feature"}, "f_d20", False),
        ({"path": "threshold.metrics.tpr", "tol": 0.005}, "0.89", True),
        ({"path": "threshold.metrics.tpr", "tol": 0.005}, "89.1%", True),  # as displayed
        ({"path": "threshold.metrics.tpr", "tol": 0.005}, "88%", False),
        ({"path": "threshold.metrics.tpr", "tol": 0.005}, "high", False),
        ({"path": "test_log.count"}, "1", True),
        ({"path": "test_log.count"}, "1,000", False),
        ({"equals": 0.99, "tol": 0.005}, "99%", True),
        ({"equals": 0.99, "tol": 0.005}, "0.95", False),
        ({"equals": 2}, "2", True),
        ({"equals": "missing"}, "Missing", True),
    ],
)
def test_checkpoint_answers(answer: dict[str, Any], text: str, ok: bool) -> None:
    assert check_answer(Answer.model_validate(answer), text, VIEW) is ok


def test_thousands_separators_are_read() -> None:
    assert check_answer(Answer.model_validate({"equals": 1000}), "1,000", VIEW) is True


def test_an_answer_with_no_live_value_is_wrong() -> None:
    assert check_answer(Answer.model_validate({"path": "models[7].family"}), "", VIEW) is False


@pytest.mark.parametrize(
    "path",
    ["ranking.feature", "ranking[0].colour", "threshold.metrics.speed", "nope", "split[0]",
     "models[x].family", "ranking[0]..feature", "test_log.count.more", ""],
)  # fmt: skip
def test_unknown_paths_are_refused(path: str) -> None:
    with pytest.raises(UnknownPath):
        check_path(path)


def test_known_paths_pass_the_check() -> None:
    for p in ("ranking[0].feature", "threshold.metrics.fpr", "models[-1].family",
              "findings.unresolved", "test_log.count", "split.confirmed"):  # fmt: skip
        check_path(p)


def _tutorial(tmp_path: Path, path: str, where: str) -> Path:
    step: dict[str, Any] = {"target": "ranking", "instruction": "Read it."}
    if where == "expect":
        step["expect"] = [{"path": path, "exists": True}]
    else:
        step["checkpoint"] = {"question": "Which?", "answer": {"path": path}, "hint": "Look."}
    data = {"id": "T1", "title": "t", "minutes": 1, "datasets": ["D02"], "takeaway": "t",
            "steps": [{"target": "ranking", "instruction": "Start."}, step]}  # fmt: skip
    p = tmp_path / "t.yaml"
    p.write_text(yaml.safe_dump(data), encoding="utf-8")
    return p


@pytest.mark.parametrize("where", ["expect", "checkpoint"])
def test_unknown_paths_fail_at_load_time(tmp_path: Path, where: str) -> None:
    with pytest.raises(TutorialError) as e:
        load_tutorial(_tutorial(tmp_path, "ranking[0].colour", where))
    assert e.value.step == 2 and "ranking[0].colour" in str(e.value)
    load_tutorial(_tutorial(tmp_path, "ranking[0].feature", where))  # a known path loads


def test_no_eval_or_exec() -> None:
    tree = ast.parse(Path(predicates_module.__file__).read_text(encoding="utf-8"))
    called = {
        n.func.id
        for n in ast.walk(tree)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
    }
    assert not called & {"eval", "exec", "compile", "__import__"}


def test_contains_tests_list_membership() -> None:
    view = {"models": [{"warnings": ["collinear_features"], "negative_features": ["f2"]}]}
    assert evaluate(P(path="models[-1].warnings", contains="collinear_features"), view)
    assert not evaluate(P(path="models[-1].warnings", contains="perfect_separation"), view)
    assert evaluate(P(path="models[0].negative_features", contains="f2"), view)
    assert not evaluate(P(path="models[3].warnings", contains="x"), view)  # missing list
    assert not evaluate(P(path="test_log.count", contains=1), VIEW)  # not a list


def test_a_rate_typed_as_a_percentage_without_the_sign() -> None:
    """Guided mode shows rates as 89.1%; a learner may type 89.1. Counts are not rates."""
    tpr = Answer.model_validate({"path": "threshold.metrics.tpr", "tol": 0.005})
    assert check_answer(tpr, "89.1", VIEW) is True
    assert check_answer(tpr, "88", VIEW) is False
    acc = Answer.model_validate({"equals": 0.99, "tol": 0.005})
    assert check_answer(acc, "99", VIEW) is True
    assert check_answer(acc, "0.99", VIEW) is True
    count = Answer.model_validate({"equals": 2})
    assert check_answer(count, "200", VIEW) is False  # a count is never a percentage
