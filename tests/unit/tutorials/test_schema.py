"""M11-T01: tutorial files (REQ-13.1-05).

A tutorial is a YAML file: content people can edit without touching code. The loader
checks its shape and reports the file, the step and the reason for anything wrong; the
checked-in generated files (JSON schema, the frontend's tour ids) must match their
sources.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from ecw.tutorials.loader import (
    Tutorial,
    TutorialError,
    load_all,
    load_tutorial,
    schema_text,
    target_known,
    tutorials_dir,
)

ROOT = Path(__file__).resolve().parents[3]
IDS = ROOT / "frontend" / "src" / "tour" / "ids.gen.json"


def _gen() -> Any:
    spec = importlib.util.spec_from_file_location(
        "gen_tutorial_files", ROOT / "scripts" / "gen_tutorial_files.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _minimal() -> dict[str, Any]:
    return {
        "id": "T1",
        "title": "Your first ROC curve",
        "minutes": 8,
        "datasets": ["D02"],
        "takeaway": "TPR, FPR and AUC.",
        "steps": [
            {"target": "home-load", "instruction": "Open the load screen.",
             "action": {"type": "click"}},
            {"target": "ranking", "instruction": "Read the ranking.",
             "expect": [{"path": "split.confirmed", "equals": False}],
             "checkpoint": {"question": "Which feature has the highest AUC?",
                            "answer": {"path": "ranking[0].feature"},
                            "hint": "The table is sorted by AUC."}},
        ],
    }  # fmt: skip


def _write(tmp_path: Path, data: dict[str, Any], name: str = "t1.yaml") -> Path:
    p = tmp_path / name
    p.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8", newline="\n")
    return p


def test_minimal_tutorial_loads(tmp_path: Path) -> None:
    t = load_tutorial(_write(tmp_path, _minimal()))
    assert isinstance(t, Tutorial)
    assert (t.id, t.minutes, t.datasets) == ("T1", 8, ["D02"])
    assert t.steps[0].action is not None and t.steps[0].action.type == "click"
    assert t.steps[1].checkpoint is not None
    assert t.steps[1].checkpoint.answer.path == "ranking[0].feature"
    assert t.steps[0].expect == []


@pytest.mark.parametrize(
    "action",
    [
        {"type": "click"},
        {"type": "set_value", "value": "0.01"},
        {"type": "select", "value": "target_fpr"},
        {"type": "drag_threshold_to", "value": 1.25},
        {"type": "press_keys", "keys": ["ArrowRight", "Shift+ArrowRight"]},
        {"type": "navigate", "screen": "single"},
        {"type": "load_dataset", "dataset": "D02"},
        {"type": "upload_shipped", "file": "D13.csv"},
    ],
)
def test_every_action_kind_loads(tmp_path: Path, action: dict[str, Any]) -> None:
    data = _minimal()
    data["steps"][0]["action"] = action
    t = load_tutorial(_write(tmp_path, data))
    assert t.steps[0].action is not None and t.steps[0].action.type == action["type"]


@pytest.mark.parametrize(
    ("mutate", "step", "reason"),
    [
        (lambda d: d.pop("takeaway"), None, "takeaway"),
        (lambda d: d.update(minutes=0), None, "minutes"),
        (lambda d: d.update(datasets=["X1"]), None, "datasets"),
        (lambda d: d.update(steps=[]), None, "steps"),
        (lambda d: d.update(extra=1), None, "extra"),
        (lambda d: d["steps"][1].pop("target"), 2, "target"),
        (lambda d: d["steps"][1].update(instruction=""), 2, "instruction"),
        (lambda d: d["steps"][0].update(action={"type": "fly"}), 1, "action"),
        (lambda d: d["steps"][0].update(action={"type": "set_value"}), 1, "value"),
        (lambda d: d["steps"][1]["expect"][0].update(lte=3), 2, "one operator"),
        (lambda d: d["steps"][1]["expect"][0].pop("equals"), 2, "one operator"),
        (lambda d: d["steps"][1]["expect"].append({"path": "x", "approx": 1}), 2, "tol"),
        (lambda d: d["steps"][1]["checkpoint"].pop("hint"), 2, "hint"),
    ],
)
def test_invalid_files_name_file_step_and_reason(
    tmp_path: Path, mutate: Any, step: int | None, reason: str
) -> None:
    data = _minimal()
    mutate(data)
    path = _write(tmp_path, data)
    with pytest.raises(TutorialError) as e:
        load_tutorial(path)
    msg = str(e.value)
    assert msg.startswith("t1.yaml"), msg
    assert e.value.file == "t1.yaml"
    assert e.value.step == step, msg  # 1-based, as an author counts them
    if step is not None:
        assert f"step {step}" in msg
    assert reason in msg


def test_unreadable_yaml_names_the_file(tmp_path: Path) -> None:
    p = tmp_path / "broken.yaml"
    p.write_text("id: T1\nsteps: [\n", encoding="utf-8")
    with pytest.raises(TutorialError) as e:
        load_tutorial(p)
    assert str(e.value).startswith("broken.yaml") and e.value.step is None


def test_unknown_target_is_rejected(tmp_path: Path) -> None:
    data = _minimal()
    data["steps"][1]["target"] = "no-such-element"
    with pytest.raises(TutorialError) as e:
        load_tutorial(_write(tmp_path, data), known_ids={"home-load", "ranking"})
    assert e.value.step == 2 and "no-such-element" in str(e.value)


@pytest.mark.parametrize("v2", ["T7", "T9"])
def test_v2_tutorials_are_filtered_out(tmp_path: Path, v2: str) -> None:
    data = _minimal()
    data["id"] = v2
    with pytest.raises(TutorialError, match="v2"):
        load_tutorial(_write(tmp_path, data))


def test_duplicate_ids_in_a_directory_are_rejected(tmp_path: Path) -> None:
    _write(tmp_path, _minimal(), "a.yaml")
    _write(tmp_path, _minimal(), "b.yaml")
    with pytest.raises(TutorialError, match="T1"):
        load_all(tmp_path)


def test_shipped_tutorials_valid() -> None:
    """Every shipped file loads, and every target names an element the frontend renders."""
    known = set(json.loads(IDS.read_text(encoding="utf-8")))
    files = sorted(tutorials_dir().glob("*.yaml"))
    loaded = load_all(known_ids=known)
    assert sorted(loaded) == sorted(load_tutorial(f).id for f in files)
    for t in loaded.values():
        assert t.id not in ("T7", "T9")
        assert all(target_known(s.target, known) for s in t.steps)


def test_editing_an_instruction_changes_the_content(tmp_path: Path) -> None:
    """No caching and no compiled copy: the YAML on disk is the content."""
    d = tmp_path / "tutorials"
    d.mkdir()
    p = _write(d, _minimal())
    assert load_all(d)["T1"].steps[0].instruction == "Open the load screen."
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    data["steps"][0]["instruction"] = "Press Load."
    _write(d, data)
    assert load_all(d)["T1"].steps[0].instruction == "Press Load."


def test_schema_json_is_fresh() -> None:
    current = (ROOT / "ecw" / "tutorials" / "schema.json").read_text(encoding="utf-8")
    assert current == schema_text(), "run: uv run python scripts/gen_tutorial_files.py"


def test_tour_ids_are_fresh() -> None:
    gen = _gen()
    assert IDS.read_text(encoding="utf-8") == gen.tour_ids_text(), (
        "run: uv run python scripts/gen_tutorial_files.py"
    )


def test_tour_id_scan_expands_the_stepper_and_rejects_unknown_templates(tmp_path: Path) -> None:
    gen = _gen()
    ids = json.loads(gen.tour_ids_text())
    assert {"home-load", "criterion", "step-load", "step-report"} <= set(ids)
    assert ids == sorted(set(ids))
    src = tmp_path / "X.tsx"
    src.write_text("<div data-tour-id={`row-${i}`} />", encoding="utf-8")
    with pytest.raises(ValueError, match="row-"):
        gen.scan([src], step_ids=["load"])


def test_fixture_tutorials_valid() -> None:
    """The E2E fixture tutorials point at elements the frontend renders, too."""
    known = set(json.loads(IDS.read_text(encoding="utf-8")))
    loaded = load_all(ROOT / "tests" / "fixtures" / "tutorials", known_ids=known)
    assert "FX" in loaded and len(loaded["FX"].steps) == 4


def test_checkpoint_read_says_where_the_answer_is_shown(tmp_path: Path) -> None:
    data = _minimal()
    data["steps"][1]["checkpoint"]["read"] = {
        "selector": "[data-testid=ranking-table] tbody tr:first-child td:first-child",
        "pattern": r"^(\S+)",
    }
    cp = load_tutorial(_write(tmp_path, data)).steps[1].checkpoint
    assert cp is not None and cp.read is not None and cp.read.pattern == r"^(\S+)"
    data["steps"][1]["checkpoint"]["read"]["pattern"] = "(unclosed"
    with pytest.raises(TutorialError) as e:
        load_tutorial(_write(tmp_path, data))
    assert e.value.step == 2 and "pattern" in str(e.value)


def test_row_patterns_match_any_feature_row() -> None:
    known = {"ranking", "feature-*"}
    assert target_known("feature-road_angle_deg", known)
    assert target_known("ranking", known)
    assert not target_known("feature-", known)
    assert not target_known("features", known)


def test_tour_id_scan_reads_feature_rows(tmp_path: Path) -> None:
    gen = _gen()
    src = tmp_path / "T.tsx"
    src.write_text("<DataTable rowTourId={(r) => `feature-${r.feature}`} />", encoding="utf-8")
    assert gen.scan([src], step_ids=[]) == ["feature-*"]
    src.write_text("<DataTable rowTourId={(r) => `x-${r.id}`} />", encoding="utf-8")
    with pytest.raises(ValueError, match="row tour id"):
        gen.scan([src], step_ids=[])


def test_v1_ships_t1_to_t6_and_t8() -> None:
    """Spec §13.2 with SPEC_NOTES N01: T7 and T9 are v2."""
    assert sorted(load_all()) == ["T1", "T2", "T3", "T4", "T5", "T6", "T8"]
