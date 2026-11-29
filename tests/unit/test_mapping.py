"""M2-T05: role inference and the mapping model (REQ-4-04..06, REQ-4-08..11)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from ecw.core.io import RawTable, SourceInfo
from ecw.core.mapping import ColumnMapping, MappingError, Role, infer_mapping


def raw(columns: dict[str, list[str]]) -> RawTable:
    frame = pd.DataFrame(columns, dtype=str)
    n = len(frame)
    import numpy as np

    return RawTable(tuple(columns), frame, np.arange(2, n + 2), SourceInfo("t.csv", "0" * 64, 0))


def base(**label_cols: list[str]) -> dict[str, list[str]]:
    cols = {"speed": ["1.0", "2.5", "3.1", "0.2"], "note": ["a", "b", "c", "d"]}
    cols.update(label_cols)
    return cols


@pytest.mark.parametrize("name", ["label", "Class", "GT", "is_event", "IS_TRUE"])
def test_label_inference_by_name(name: str) -> None:
    cols = base(other=["x", "y", "x", "y"], **{name: ["1", "0", "1", "0"]})
    assert infer_mapping(raw(cols)).label == name


def test_label_inference_only_binary_column() -> None:
    cols = base(outcome=["hit", "miss", "hit", "hit"])
    assert infer_mapping(raw(cols)).label == "outcome"


def test_label_inference_ambiguous_leaves_it_unset() -> None:
    cols = base(a=["x", "y", "x", "y"], b=["p", "q", "q", "p"])
    m = infer_mapping(raw(cols))
    assert m.label is None
    assert any(n.code == "label_ambiguous" for n in m.notes)


@pytest.mark.parametrize(
    ("values", "positive"),
    [
        (["true", "false", "TRUE", "False"], "true"),
        (["1", "0", "1", "0"], "1"),
        (["Yes", "no", "YES", "No"], "yes"),
        (["T", "F", "t", "f"], "t"),
        (["pos", "neg", "pos", "neg"], "pos"),
        (["1.0", "0.0", "1.0", "0.0"], "1.0"),
        (["TRUE", "FALSE", "TRUE", "FALSE"], "true"),  # Excel booleans
    ],
)
def test_positive_value(values: list[str], positive: str) -> None:
    m = infer_mapping(raw(base(label=values)))
    assert m.positive == positive and not m.needs_confirmation


def test_unknown_pair_needs_confirmation() -> None:
    m = infer_mapping(raw(base(label=["event", "noise", "event", "noise"])))
    assert m.positive == "noise"  # last in sort order
    assert m.needs_confirmation


def test_swap_positive() -> None:
    m = infer_mapping(raw(base(label=["1", "0", "1", "0"])))
    swapped = m.swap_positive()
    assert swapped.positive == "0" and swapped.negative == "1"
    assert m.positive == "1"  # immutable
    assert not swapped.needs_confirmation


def test_optional_roles_not_inferred() -> None:
    cols = base(
        label=["1", "0", "1", "0"],
        clip_id=["c1", "c1", "c2", "c2"],
        t=["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"],
    )
    m = infer_mapping(raw(cols))
    assert Role.GROUP not in m.roles.values()
    assert Role.TIME not in m.roles.values()
    assert Role.METADATA not in m.roles.values()


def test_other_columns_ignored() -> None:
    m = infer_mapping(raw(base(label=["1", "0", "1", "0"])))
    assert m.roles == {"speed": Role.FEATURE, "note": Role.IGNORE, "label": Role.LABEL}


def test_two_labels_rejected() -> None:
    m = infer_mapping(raw(base(label=["1", "0", "1", "0"], flag=["a", "b", "a", "b"])))
    with pytest.raises(MappingError, match="one label"):
        m.with_role("flag", Role.LABEL)


def test_set_label_moves_previous_label_to_ignore() -> None:
    m = infer_mapping(raw(base(label=["1", "0", "1", "0"], flag=["a", "b", "a", "b"])))
    m2 = m.with_label("flag")
    assert m2.label == "flag" and m2.roles["label"] == Role.IGNORE
    assert m2.positive in {"a", "b"}


def test_user_assigns_group_and_metadata() -> None:
    m = infer_mapping(raw(base(label=["1", "0", "1", "0"])))
    m2 = m.with_role("note", Role.METADATA)
    assert m2.roles["note"] == Role.METADATA and m2.features == ("speed",)


def test_json_round_trip() -> None:
    m = infer_mapping(raw(base(label=["yes", "no", "yes", "no"])))
    assert ColumnMapping.from_json(m.to_json()) == m


def test_d02_shipped_inference() -> None:
    from ecw.core.io import read_table

    path = Path(__file__).resolve().parents[2] / "ecw" / "synth" / "data" / "D02.csv"
    m = infer_mapping(read_table(path))
    assert m.label == "label" and m.positive == "1"
    assert m.features == ("f_d00", "f_d05", "f_d10", "f_d15", "f_d20", "f_d30")


def _distinct_reference(cells: list[str], limit: int = 3) -> set[str]:
    """The definition, written out: the first `limit` distinct trimmed, case-folded,
    non-missing values in file order."""
    out: list[str] = []
    for c in cells:
        v = str(c).strip().casefold()
        if v in ("", "nan", "null") or v in out:
            continue
        out.append(v)
        if len(out) == limit:
            break
    return set(out)


@pytest.mark.parametrize("seed", range(20))
def test_distinct_matches_its_definition(seed: int) -> None:
    import random

    import pandas as pd

    from ecw.core.mapping import _distinct

    rnd = random.Random(seed)
    pool = ["Yes", " yes", "NO", "no ", "", "nan", "NULL", " 1", "1", "0", "maybe", "Maybe "]
    cells = [rnd.choice(pool) for _ in range(rnd.randint(0, 40))]
    assert _distinct(pd.Series(cells, dtype=object)) == _distinct_reference(cells)
