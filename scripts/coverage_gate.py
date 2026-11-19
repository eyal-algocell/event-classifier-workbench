"""Engine coverage gate: line >= 90% and branch >= 80%, checked separately (spec §14.1).

coverage.py's own ``fail_under`` combines lines and branches into one number, so it
cannot express the spec's two thresholds. This reads ``coverage json`` output instead.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

LINE_MIN = 90.0
BRANCH_MIN = 80.0


def _pct(covered: int, total: int) -> float:
    return 100.0 if total == 0 else 100.0 * covered / total


def check_totals(path: Path, *, line_min: float, branch_min: float) -> tuple[bool, str]:
    totals = json.loads(path.read_text(encoding="utf-8"))["totals"]
    line = _pct(int(totals.get("covered_lines", 0)), int(totals.get("num_statements", 0)))
    branch = _pct(int(totals.get("covered_branches", 0)), int(totals.get("num_branches", 0)))
    passed = line >= line_min and branch >= branch_min
    message = (
        f"ecw.core coverage: line {line:.1f}% (min {line_min:.0f}%), "
        f"branch {branch:.1f}% (min {branch_min:.0f}%)"
    )
    return passed, message


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("json_path", type=Path)
    args = parser.parse_args(argv)
    passed, message = check_totals(args.json_path, line_min=LINE_MIN, branch_min=BRANCH_MIN)
    print(message + ("" if passed else "  -> FAILED"))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
