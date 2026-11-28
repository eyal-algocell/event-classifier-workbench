"""Tutorial files (spec §13.1, REQ-13.1-05; M11-T01).

A tutorial is a YAML file in this package: steps, the element each step points at
(a ``data-tour-id``), what the app may do for the user, and the state the step expects.
Authors edit the YAML; nothing is compiled or cached, so the file on disk is the
content. Errors name the file, the step (counted from 1, as an author counts) and the
reason.

The shape is defined once, by the pydantic models below; ``schema.json`` beside this
module is generated from them for editors and reviewers (``scripts/gen_tutorial_files.py``).
"""

from __future__ import annotations

import json
import re
from importlib import resources
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from ecw.tutorials.predicates import UnknownPath, check_path

V2_IDS = frozenset({"T7", "T9"})  # rules/nonlinear and leakage tutorials: v2 (SPEC_NOTES N01)
CORE_IDS = ("T1", "T2", "T3", "T4", "T5")  # the core path (spec §13.2)

Text = Annotated[str, Field(min_length=1)]
OPERATORS = ("equals", "approx", "in", "contains", "exists", "gte", "lte")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class Predicate(_Model):
    """One check on the tutorial view of the session: ``path`` and exactly one operator."""

    path: Text
    equals: Any = None
    approx: float | None = None
    tol: float | None = Field(default=None, gt=0)
    in_: list[Any] | None = Field(default=None, alias="in")
    contains: Any = None  # the value at path is a list that includes this
    exists: bool | None = None
    gte: float | None = None
    lte: float | None = None

    @model_validator(mode="before")
    @classmethod
    def _one_operator(cls, data: Any) -> Any:
        if isinstance(data, dict):
            given = [op for op in OPERATORS if op in data]
            if len(given) != 1:
                raise ValueError(f"needs exactly one operator of {', '.join(OPERATORS)}")
            if "approx" in data and "tol" not in data:
                raise ValueError("approx needs tol")
            if "tol" in data and "approx" not in data:
                raise ValueError("tol goes with approx only")
        return data

    @property
    def operator(self) -> str:
        given = {"in" if f == "in_" else f for f in self.model_fields_set}
        return next(op for op in OPERATORS if op in given)


class Answer(_Model):
    """How a checkpoint answer is checked: against the live value at ``path``, or against
    a fixed ``equals``; ``tol`` allows a numeric answer to be off by that much."""

    path: str | None = Field(default=None, min_length=1)
    equals: Any = None
    tol: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _source(self) -> Answer:
        if (self.path is None) == ("equals" not in self.model_fields_set):
            raise ValueError("an answer needs either path or equals")
        return self


class Read(_Model):
    """Where the screen shows the answer: an element (CSS selector) and, optionally, a
    regular expression whose first group is the answer in its text. Authors document the
    place; the E2E runner answers from it as a learner would (M11-T05)."""

    selector: Text
    pattern: str | None = None

    @field_validator("pattern")
    @classmethod
    def _compiles(cls, v: str | None) -> str | None:
        if v is not None:
            try:
                re.compile(v)
            except re.error as e:
                raise ValueError(f"pattern does not compile: {e}") from e
        return v


class Checkpoint(_Model):
    question: Text
    answer: Answer
    hint: Text
    read: Read | None = None


class Click(_Model):
    type: Literal["click"]


class SetValue(_Model):
    type: Literal["set_value"]
    value: str


class Select(_Model):
    type: Literal["select"]
    value: str


class DragThresholdTo(_Model):
    type: Literal["drag_threshold_to"]
    value: float


class PressKeys(_Model):
    type: Literal["press_keys"]
    keys: list[Text] = Field(min_length=1)


class Navigate(_Model):
    type: Literal["navigate"]
    screen: Literal["home", "load", "profile", "single", "split", "combine", "report"]


class LoadDataset(_Model):
    type: Literal["load_dataset"]
    dataset: Annotated[str, Field(pattern=r"^D\d{2}$")]


class UploadShipped(_Model):
    type: Literal["upload_shipped"]
    file: Text


Action = Annotated[
    Click | SetValue | Select | DragThresholdTo | PressKeys | Navigate | LoadDataset
    | UploadShipped,
    Field(discriminator="type"),
]  # fmt: skip


class Step(_Model):
    target: Text
    instruction: Text
    action: Action | None = None
    expect: list[Predicate] = Field(default_factory=list)
    checkpoint: Checkpoint | None = None


class Tutorial(_Model):
    id: Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]*$")]
    title: Text
    minutes: int = Field(gt=0)
    datasets: list[Annotated[str, Field(pattern=r"^D\d{2}$")]] = Field(min_length=1)
    takeaway: Text
    steps: list[Step] = Field(min_length=1)


class TutorialError(ValueError):
    """A tutorial file that cannot be used, with where and why."""

    def __init__(self, file: str, step: int | None, reason: str) -> None:
        self.file, self.step, self.reason = file, step, reason
        where = file if step is None else f"{file}: step {step}"
        super().__init__(f"{where}: {reason}")


def target_known(target: str, known: set[str]) -> bool:
    """``known`` holds tour ids and patterns such as ``feature-*`` (a row per feature)."""
    return target in known or any(
        k.endswith("*") and target.startswith(k[:-1]) and len(target) > len(k) - 1 for k in known
    )


def tutorials_dir() -> Path:
    return Path(str(resources.files("ecw.tutorials")))


def _from_validation(file: str, err: ValidationError) -> TutorialError:
    first = err.errors()[0]
    loc = list(first["loc"])
    step = None
    if len(loc) >= 2 and loc[0] == "steps" and isinstance(loc[1], int):
        step = loc[1] + 1
        loc = loc[2:]
    field = ".".join(str(p) for p in loc)
    msg = first["msg"]
    return TutorialError(file, step, f"{field}: {msg}" if field else msg)


def load_tutorial(path: Path, known_ids: set[str] | None = None) -> Tutorial:
    """Read and check one file. ``known_ids`` (the frontend's tour ids), when given, must
    contain every step's target."""
    name = path.name
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as e:
        raise TutorialError(name, None, f"cannot read: {e}") from e
    if not isinstance(data, dict):
        raise TutorialError(name, None, "a tutorial file must be a mapping")
    if data.get("id") in V2_IDS:
        raise TutorialError(name, None, f"{data['id']} is a v2 tutorial, not part of v1")
    try:
        tutorial = Tutorial.model_validate(data)
    except ValidationError as e:
        raise _from_validation(name, e) from e
    for i, step in enumerate(tutorial.steps, start=1):
        if known_ids is not None and not target_known(step.target, known_ids):
            raise TutorialError(name, i, f"target: no element has tour id {step.target!r}")
        paths = [p.path for p in step.expect]
        if step.checkpoint is not None and step.checkpoint.answer.path is not None:
            paths.append(step.checkpoint.answer.path)
        for p in paths:
            try:
                check_path(p)
            except UnknownPath as e:
                raise TutorialError(name, i, f"path: {e}") from e
    return tutorial


def load_all(
    directory: Path | None = None, known_ids: set[str] | None = None
) -> dict[str, Tutorial]:
    """Every tutorial in ``directory`` (default: the shipped ones), by id."""
    out: dict[str, Tutorial] = {}
    for path in sorted((directory or tutorials_dir()).glob("*.yaml")):
        t = load_tutorial(path, known_ids)
        if t.id in out:
            raise TutorialError(path.name, None, f"tutorial id {t.id} is used by another file")
        out[t.id] = t
    return out


def schema_text() -> str:
    return json.dumps(Tutorial.model_json_schema(by_alias=True), indent=2, sort_keys=True) + "\n"
