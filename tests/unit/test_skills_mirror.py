"""The agent skills ship twice: .claude/skills for Claude Code, .agent/skills for Antigravity.

The two trees must be identical (scripts/sync_skills.py copies one to the other), and every
skill must have the frontmatter both tools read.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / ".claude" / "skills"
MIRROR = ROOT / ".agent" / "skills"


def _files(base: Path) -> dict[str, bytes]:
    return {
        p.relative_to(base).as_posix(): p.read_bytes().replace(b"\r\n", b"\n")
        for p in sorted(base.rglob("*"))
        if p.is_file()
    }


def test_antigravity_skills_mirror_claude_code_skills() -> None:
    source, mirror = _files(SOURCE), _files(MIRROR)
    assert source, "no skills under .claude/skills"
    assert sorted(mirror) == sorted(source), "run: uv run python scripts/sync_skills.py"
    changed = [k for k in source if source[k] != mirror[k]]
    assert not changed, f"differs from .claude/skills: {changed}; run scripts/sync_skills.py"


def test_every_skill_has_name_and_description() -> None:
    skills = sorted(SOURCE.glob("*/SKILL.md"))
    assert {p.parent.name for p in skills} >= {"ecw-analysis", "ecw-develop"}
    for p in skills:
        text = p.read_text(encoding="utf-8")
        front = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
        assert front, f"{p}: no YAML frontmatter"
        assert re.search(rf"^name: {re.escape(p.parent.name)}$", front.group(1), re.M), p
        assert re.search(r"^description: .{50,}", front.group(1), re.M), p
