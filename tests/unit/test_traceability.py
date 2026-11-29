"""M0-T08: traceability checker (implementation brief §4.2, §5.1)."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.check_traceability import (
    Row,
    check,
    derive_status,
    parse_matrix,
    parse_plan_tasks,
)

ROOT = Path(__file__).resolve().parents[2]

PLAN = """
## M0 — x
### [x] M0-T01 Done task
### [ ] M0-T02 Open task
### [ ] M1-T01 Later task
"""

HEADER = (
    "| REQ ID | § | Requirement | Rel | Task(s) | Test ID(s) | Test file::function | Status |\n"
    "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
)


def matrix(*rows: str) -> str:
    return HEADER + "\n".join(rows) + "\n"


@pytest.fixture
def tests_root(tmp_path: Path) -> Path:
    (tmp_path / "unit").mkdir()
    (tmp_path / "unit" / "test_a.py").write_text(
        "def test_one() -> None:\n    pass\n\ndef test_param(x) -> None:\n    pass\n",
        encoding="utf-8",
    )
    return tmp_path


def test_parse_plan_tasks_reads_done_state() -> None:
    assert parse_plan_tasks(PLAN) == {"M0-T01": True, "M0-T02": False, "M1-T01": False}


def test_parse_matrix_rows() -> None:
    rows = parse_matrix(
        matrix(
            "| REQ-1-01 | 1 | Does a thing | v1 | M0-T01, M0-T02 | — "
            "| unit/test_a.py::test_one | planned |"
        )
    )
    assert rows == [
        Row(
            "REQ-1-01",
            "1",
            "Does a thing",
            "v1",
            ("M0-T01", "M0-T02"),
            "unit/test_a.py::test_one",
            "planned",
        )
    ]


def test_every_v1_req_has_task_and_test(tests_root: Path) -> None:
    text = matrix(
        "| REQ-1-01 | 1 | No task | v1 | — | — | unit/test_a.py::test_one | planned |",
        "| REQ-1-02 | 1 | No test | v1 | M0-T01 | — | — | planned |",
        "| REQ-1-03 | 1 | Deferred | v2 | — | — | — | deferred |",
    )
    errors = check(PLAN, text, tests_root)
    assert any("REQ-1-01" in e and "no task" in e for e in errors)
    assert any("REQ-1-02" in e and "no test" in e for e in errors)
    assert not any("REQ-1-03" in e for e in errors)


def test_task_ids_exist_in_plan(tests_root: Path) -> None:
    text = matrix("| REQ-1-01 | 1 | X | v1 | M9-T99 | — | unit/test_a.py::test_one | planned |")
    errors = check(PLAN, text, tests_root)
    assert any("M9-T99" in e and "not in PLAN" in e for e in errors)


def test_every_plan_task_appears_in_matrix(tests_root: Path) -> None:
    text = matrix("| REQ-1-01 | 1 | X | v1 | M0-T01 | — | unit/test_a.py::test_one | planned |")
    errors = check(PLAN, text, tests_root)
    assert any("M0-T02" in e and "not referenced" in e for e in errors)
    assert any("M1-T01" in e for e in errors)


def test_passing_rows_point_to_real_tests(tests_root: Path) -> None:
    text = matrix(
        "| REQ-1-01 | 1 | X | v1 | M0-T01 | — | unit/test_a.py::test_missing | passing |",
        "| REQ-1-02 | 1 | Y | v1 | M0-T01 | — | unit/test_a.py::test_param[case-1] | passing |",
        "| REQ-1-03 | 1 | Z | v1 | M0-T02, M1-T01 | — | unit/nope.py::test_x | planned |",
    )
    errors = check(PLAN + "### [x] M0-T09 pad\n", text, tests_root, require_all_tasks=False)
    assert any("REQ-1-01" in e and "test_missing" in e for e in errors)
    assert not any("REQ-1-02" in e for e in errors)  # parametrized id resolves
    assert not any("REQ-1-03" in e for e in errors)  # only passing rows are resolved


def test_passing_requires_all_tasks_done(tests_root: Path) -> None:
    text = matrix(
        "| REQ-1-01 | 1 | X | v1 | M0-T01, M0-T02 | — | unit/test_a.py::test_one | passing |"
    )
    errors = check(PLAN, text, tests_root, require_all_tasks=False)
    assert any("REQ-1-01" in e and "M0-T02" in e for e in errors)


def test_unknown_status_rejected(tests_root: Path) -> None:
    text = matrix("| REQ-1-01 | 1 | X | v1 | M0-T01 | — | unit/test_a.py::test_one | done |")
    errors = check(PLAN, text, tests_root, require_all_tasks=False)
    assert any("status" in e for e in errors)


def test_duplicate_ids_rejected(tests_root: Path) -> None:
    row = "| REQ-1-01 | 1 | X | v1 | M0-T01 | — | unit/test_a.py::test_one | planned |"
    errors = check(PLAN, matrix(row, row), tests_root, require_all_tasks=False)
    assert any("duplicate" in e for e in errors)


def test_release_mode_requires_passing_or_manual(tests_root: Path) -> None:
    text = matrix("| REQ-1-01 | 1 | X | v1 | M0-T02 | — | unit/test_a.py::test_one | planned |")
    errors = check(PLAN, text, tests_root, require_all_tasks=False, release=True)
    assert any("REQ-1-01" in e and "release" in e for e in errors)


def test_manual_rows_need_checklist_reference(tests_root: Path) -> None:
    text = matrix("| REQ-1-01 | 1 | X | v1 | M0-T01 | — | to be decided | manual |")
    errors = check(PLAN, text, tests_root, require_all_tasks=False)
    assert any("REQ-1-01" in e and "manual" in e for e in errors)


@pytest.mark.parametrize(
    ("done", "expected"),
    [
        ({"A": True, "B": True}, "passing"),
        ({"A": True, "B": False}, "in progress"),
        ({"A": False, "B": False}, "planned"),
    ],
)
def test_derive_status(done: dict[str, bool], expected: str) -> None:
    assert derive_status(("A", "B"), done) == expected


def test_real_documents_are_consistent() -> None:
    plan = (ROOT / "docs" / "PLAN.md").read_text(encoding="utf-8")
    mat = (ROOT / "docs" / "TRACEABILITY.md").read_text(encoding="utf-8")
    assert check(plan, mat, ROOT / "tests") == []


@pytest.mark.parametrize(
    ("tasks", "status"),
    [
        ("M0-T01", "planned"),  # task done, status not advanced
        ("M0-T02", "in progress"),  # nothing done, status ahead of the plan
        ("M0-T01, M0-T02", "planned"),
    ],
)
def test_status_must_match_plan(tests_root: Path, tasks: str, status: str) -> None:
    text = matrix(f"| REQ-1-01 | 1 | X | v1 | {tasks} | — | unit/test_a.py::test_one | {status} |")
    errors = check(PLAN, text, tests_root, require_all_tasks=False)
    assert any("REQ-1-01" in e and "status" in e for e in errors), errors


def test_manual_anchor_must_exist_in_the_checklist(tests_root: Path) -> None:
    """M12-T10: every manual row's anchor is a section of docs/RELEASE_CHECKLIST.md."""
    text = matrix(
        "| REQ-1-01 | 1 | X | v1 | M0-T01 | — | manual: RELEASE_CHECKLIST.md#sus | manual |",
        "| REQ-1-02 | 1 | Y | v1 | M0-T01 | — | manual: RELEASE_CHECKLIST.md#gone | manual |",
    )
    checklist = '## SUS\n<a id="sus"></a>\nProcedure...\n'
    errors = check(PLAN, text, tests_root, require_all_tasks=False, checklist=checklist)
    assert errors == ["REQ-1-02: RELEASE_CHECKLIST.md has no anchor 'gone'"]
    missing = check(PLAN, text, tests_root, require_all_tasks=False, checklist="")
    assert len(missing) == 2


def test_real_checklist_has_every_manual_anchor() -> None:
    plan = (ROOT / "docs" / "PLAN.md").read_text(encoding="utf-8")
    mat = (ROOT / "docs" / "TRACEABILITY.md").read_text(encoding="utf-8")
    checklist = (ROOT / "docs" / "RELEASE_CHECKLIST.md").read_text(encoding="utf-8")
    assert check(plan, mat, ROOT / "tests", checklist=checklist) == []
