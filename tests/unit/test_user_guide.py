"""M11-T13, REQ-15-15: the user guide is generated from the metric catalog and the shipped
tutorials, and the committed copy is never stale."""

from __future__ import annotations

import re
from pathlib import Path

from ecw.cli import main
from ecw.core.catalog import FIELDS, load_catalog
from ecw.docs_gen import BEGIN, END, generate_guide
from ecw.tutorials.loader import load_all

ROOT = Path(__file__).resolve().parents[2]
GUIDE = ROOT / "docs" / "USER_GUIDE.md"


def _block(text: str, name: str) -> str:
    pattern = re.escape(BEGIN.format(name)) + r"(.*?)" + re.escape(END.format(name))
    m = re.search(pattern, text, re.S)
    assert m is not None, f"no generated block {name!r}"
    return m.group(1)


def test_one_section_per_metric_with_its_six_fields() -> None:
    block = _block(generate_guide(), "metrics")
    catalog = load_catalog()
    sections = re.findall(r"^### (.+)$", block, re.M)
    assert len(sections) == len(catalog)
    for key, entry in catalog.items():
        start = block.index(f'<a id="metric-{key}"></a>')
        nxt = block.find('<a id="metric-', start + 1)
        section = block[start : nxt if nxt != -1 else len(block)]
        assert f"### {entry['name']}" in section
        for field in FIELDS[1:]:  # name is the heading
            label = field.replace("_", " ").capitalize()
            assert f"**{label}" in section, (key, field)
            if entry.get(field):
                assert str(entry[field]).split("{")[0].strip()[:40] in section, (key, field)


def test_one_section_per_tutorial_with_steps_and_takeaway() -> None:
    block = _block(generate_guide(), "tutorials")
    tutorials = load_all()
    assert set(re.findall(r"^### (T\d+)\b", block, re.M)) == set(tutorials)
    for t in tutorials.values():
        start = block.index(f"### {t.id} ")
        nxt = block.find("\n### ", start + 1)
        section = block[start : nxt if nxt != -1 else len(block)]
        assert t.title in section and f"{t.minutes} min" in section
        assert " ".join(t.takeaway.split()) in " ".join(section.split())
        for step in t.steps:
            assert " ".join(step.instruction.split()) in " ".join(section.split())
            if step.checkpoint:
                assert step.checkpoint.question in section


def test_guide_is_current() -> None:
    """A stale guide fails: run `ecw docs` after changing the catalog or a tutorial."""
    assert GUIDE.read_text(encoding="utf-8") == generate_guide(), "run: uv run ecw docs"


def test_no_hand_written_metric_definitions_outside_the_generated_blocks() -> None:
    text = generate_guide()
    outside = text
    for name in ("metrics", "tutorials"):
        outside = outside.replace(_block(text, name), "")
    for entry in load_catalog().values():
        assert entry["meaning"] not in outside
        assert "**Formula" not in outside


def test_cli_writes_and_checks_the_guide(tmp_path: Path) -> None:
    out = tmp_path / "GUIDE.md"
    assert main(["docs", "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == generate_guide()
    assert main(["docs", "--out", str(out), "--check"]) == 0
    out.write_text("stale", encoding="utf-8")
    assert main(["docs", "--out", str(out), "--check"]) == 1
