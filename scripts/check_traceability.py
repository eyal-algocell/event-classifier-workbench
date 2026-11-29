"""Check docs/TRACEABILITY.md against docs/PLAN.md and the test tree (M0-T08).

Rules:
- every v1 row names at least one plan task and a test (or a manual checklist anchor);
- every task named in the matrix is a task heading in the plan, and every plan task
  appears in the matrix;
- a v1 row's status equals what the plan's checkboxes imply (see ``--update``);
- a ``passing`` row has all its tasks checked off in the plan and names a test
  function that exists. ``passing`` therefore means "every task done and the named
  test exists"; that the test actually passes is shown by the CI run, not here;
- ``--release``: every v1 row is ``passing`` or ``manual``.

``--update`` rewrites each v1 row's status from the plan's checkboxes
(all tasks done -> passing, some -> in progress, none -> planned); manual and
deferred rows are left alone.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAN_PATH = ROOT / "docs" / "PLAN.md"
MATRIX_PATH = ROOT / "docs" / "TRACEABILITY.md"
TESTS_ROOT = ROOT / "tests"

STATUSES = {"planned", "in progress", "passing", "manual", "deferred"}
TASK_RE = re.compile(r"M\d+-T\d+")
HEADING_RE = re.compile(r"^###\s+\[( |x)\]\s+(M\d+-T\d+)\b", re.MULTILINE)


@dataclass(frozen=True)
class Row:
    req: str
    section: str
    text: str
    release: str
    tasks: tuple[str, ...]
    test: str
    status: str


def parse_plan_tasks(plan: str) -> dict[str, bool]:
    """Task ID -> whether its heading checkbox is ticked."""
    return {m.group(2): m.group(1) == "x" for m in HEADING_RE.finditer(plan)}


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse_matrix(text: str) -> list[Row]:
    rows: list[Row] = []
    for line in text.splitlines():
        if not line.startswith("| ") or line.startswith("| REQ ID") or line.startswith("| ---"):
            continue
        c = _cells(line)
        if len(c) != 8:
            raise ValueError(f"matrix row has {len(c)} cells, expected 8: {line}")
        rows.append(Row(c[0], c[1], c[2], c[3], tuple(TASK_RE.findall(c[4])), c[6], c[7]))
    return rows


def derive_status(tasks: tuple[str, ...], done: dict[str, bool]) -> str:
    flags = [done.get(t, False) for t in tasks]
    if flags and all(flags):
        return "passing"
    return "in progress" if any(flags) else "planned"


def _test_exists(ref: str, tests_root: Path) -> bool:
    if "::" not in ref:
        return False
    file_part, func = ref.split("::", 1)
    path = (
        tests_root.parent / file_part
        if file_part.startswith("frontend/")
        else tests_root / file_part
    )
    if not path.is_file():
        return False
    source = path.read_text(encoding="utf-8")
    if path.suffix == ".py":
        name = func.split("[", 1)[0]
        return (
            re.search(rf"^\s*(async\s+)?def {re.escape(name)}\(", source, re.MULTILINE) is not None
        )
    return func in source  # Vitest: the test title string


def check(
    plan: str,
    matrix: str,
    tests_root: Path,
    *,
    require_all_tasks: bool = True,
    release: bool = False,
    checklist: str | None = None,
) -> list[str]:
    """``checklist``: the text of docs/RELEASE_CHECKLIST.md; when given, every manual
    row's anchor must be one of its ``<a id="...">`` anchors."""
    anchors = set(re.findall(r'<a id="([^"]+)"', checklist)) if checklist is not None else None
    done = parse_plan_tasks(plan)
    rows = parse_matrix(matrix)
    errors: list[str] = []
    seen: set[str] = set()
    referenced: set[str] = set()
    for r in rows:
        if r.req in seen:
            errors.append(f"{r.req}: duplicate row")
        seen.add(r.req)
        if r.status not in STATUSES:
            errors.append(f"{r.req}: unknown status {r.status!r}")
        referenced.update(r.tasks)
        for t in r.tasks:
            if t not in done:
                errors.append(f"{r.req}: task {t} is not in PLAN.md")
        if r.release != "v1":
            continue
        if not r.tasks:
            errors.append(f"{r.req}: v1 requirement has no task")
        if r.status == "manual":
            if not r.test.startswith("manual: RELEASE_CHECKLIST.md#"):
                errors.append(f"{r.req}: manual row must reference RELEASE_CHECKLIST.md#anchor")
            elif anchors is not None:
                anchor = r.test.split("#", 1)[1].strip()
                if anchor not in anchors:
                    errors.append(f"{r.req}: RELEASE_CHECKLIST.md has no anchor {anchor!r}")
        elif "::" not in r.test:
            errors.append(f"{r.req}: v1 requirement has no test")
        if r.status in ("planned", "in progress", "passing"):
            expected = derive_status(r.tasks, done)
            if r.status != expected:
                errors.append(
                    f"{r.req}: status {r.status!r} disagrees with the plan ({expected!r}); "
                    "run `python -m scripts.check_traceability --update`"
                )
        if r.status == "passing":
            open_tasks = [t for t in r.tasks if not done.get(t, False)]
            if open_tasks:
                errors.append(f"{r.req}: marked passing but tasks open: {', '.join(open_tasks)}")
            if not _test_exists(r.test, tests_root):
                errors.append(f"{r.req}: passing row names a missing test {r.test}")
        if release and r.status not in ("passing", "manual"):
            errors.append(f"{r.req}: release requires passing or manual, found {r.status!r}")
    if require_all_tasks:
        for t in sorted(set(done) - referenced):
            errors.append(f"{t}: plan task not referenced by any matrix row")
    return errors


def update_statuses(plan: str, matrix: str) -> str:
    """Rewrite v1 row statuses from plan checkboxes; other lines are unchanged."""
    done = parse_plan_tasks(plan)
    out: list[str] = []
    for line in matrix.splitlines():
        if line.startswith("| ") and not line.startswith(("| REQ ID", "| ---")):
            c = _cells(line)
            if len(c) == 8 and c[3] == "v1" and c[7] not in ("manual", "deferred"):
                c[7] = derive_status(tuple(TASK_RE.findall(c[4])), done)
                line = "| " + " | ".join(c) + " |"
        out.append(line)
    return "\n".join(out) + ("\n" if matrix.endswith("\n") else "")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", action="store_true", help="require every v1 row passing")
    parser.add_argument("--update", action="store_true", help="derive statuses from PLAN.md")
    args = parser.parse_args(argv)
    plan = PLAN_PATH.read_text(encoding="utf-8")
    matrix = MATRIX_PATH.read_text(encoding="utf-8")
    if args.update:
        matrix = update_statuses(plan, matrix)
        MATRIX_PATH.write_text(matrix, encoding="utf-8", newline="\n")
    checklist_path = MATRIX_PATH.parent / "RELEASE_CHECKLIST.md"
    checklist = checklist_path.read_text(encoding="utf-8") if checklist_path.is_file() else ""
    errors = check(plan, matrix, TESTS_ROOT, release=args.release, checklist=checklist)
    for e in errors:
        print(e)
    print(f"traceability: {len(parse_matrix(matrix))} rows, {len(errors)} problems")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
