"""Write the files generated for tutorials (M11-T01).

- ``frontend/src/tour/ids.gen.json``: every ``data-tour-id`` the frontend renders, so a
  tutorial step cannot point at an element that does not exist. Literal ids are read
  from the source; the stepper's ``step-${step.id}`` is expanded from ``app/steps.ts``.
  Any other computed id is refused: add it here, or write it as a literal.
- ``ecw/tutorials/schema.json``: the tutorial file schema, from the loader's models.

Run after changing either: ``uv run python scripts/gen_tutorial_files.py``.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"
IDS_OUT = SRC / "tour" / "ids.gen.json"
SCHEMA_OUT = ROOT / "ecw" / "tutorials" / "schema.json"

LITERAL = re.compile(r'data-tour-id="([^"]+)"')
COMPUTED = re.compile(r"data-tour-id=\{(`[^`]*`|[^{}]*)\}")
STEP_TEMPLATE = "`step-${step.id}`"
# A table row's id, given by its table (DataTable's rowTourId). Rows are data, so the list
# holds a pattern: "feature-*" matches the row of any feature.
ROW_TEMPLATE = "p.rowTourId?.(r)"
ROW_IDS = re.compile(r"rowTourId=\{(\([^)]*\) => `[^`]*`|[^{}]*)\}")
FEATURE_ROW = "(r) => `feature-${r.feature}`"
# Per-item ids on the Load screen: a finding's acknowledgement, by rule (V4..V10), and a
# feature's placeholder ("sentinel") confirmation.
PATTERNS = {"`ack-${f.rule}`": "ack-V*", "`sentinel-${r.feature}`": "sentinel-*"}


def step_ids() -> list[str]:
    text = (SRC / "app" / "steps.ts").read_text(encoding="utf-8")
    return re.findall(r'\{\s*id:\s*"([a-z]+)"', text)


def scan(files: list[Path], step_ids: list[str]) -> list[str]:
    found: set[str] = set()
    for f in files:
        text = f.read_text(encoding="utf-8")
        found.update(LITERAL.findall(text))
        for expr in COMPUTED.findall(text):
            if expr.strip() == STEP_TEMPLATE:
                found.update(f"step-{s}" for s in step_ids)
            elif expr.strip() in PATTERNS:
                found.add(PATTERNS[expr.strip()])
            elif expr.strip() == ROW_TEMPLATE:
                pass  # the patterns come from the tables that pass rowTourId
            else:
                raise ValueError(f"{f.name}: computed data-tour-id {expr} is not known")
        for expr in ROW_IDS.findall(text):
            if expr.strip() != FEATURE_ROW:
                raise ValueError(f"{f.name}: row tour id {expr} is not known")
            found.add("feature-*")
    return sorted(found)


def tour_ids_text() -> str:
    files = sorted(p for p in SRC.rglob("*.tsx") if "node_modules" not in p.parts)
    return json.dumps(scan(files, step_ids()), indent=2) + "\n"


def main() -> int:
    sys.path.insert(0, str(ROOT))
    from ecw.tutorials.loader import schema_text

    IDS_OUT.parent.mkdir(parents=True, exist_ok=True)
    IDS_OUT.write_text(tour_ids_text(), encoding="utf-8", newline="\n")
    SCHEMA_OUT.write_text(schema_text(), encoding="utf-8", newline="\n")
    print(f"wrote {IDS_OUT.relative_to(ROOT)} and {SCHEMA_OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
