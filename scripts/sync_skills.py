"""Copy the agent skills from .claude/skills (Claude Code) to .agent/skills (Antigravity).

.claude/skills is the source; run this after editing a skill. tests/unit/test_skills_mirror.py
fails while the two trees differ.
"""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ".claude" / "skills"
MIRROR = ROOT / ".agent" / "skills"


def main() -> None:
    if MIRROR.exists():
        shutil.rmtree(MIRROR)
    shutil.copytree(SOURCE, MIRROR)
    print(f"copied {SOURCE.relative_to(ROOT)} -> {MIRROR.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
