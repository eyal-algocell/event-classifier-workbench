"""M2-T11: handling choices record (REQ-4-17)."""

from __future__ import annotations

import json

from ecw.core.dataset import (
    HandlingChoices,
    InfinitePolicy,
    MissingPolicy,
    handling_summary,
    prepare,
)
from ecw.core.validate import detect_sentinels
from tests.unit.validate.helpers import table


def choices() -> HandlingChoices:
    return HandlingChoices(
        missing={"x": MissingPolicy.IMPUTE_MEDIAN, "z": MissingPolicy.DROP_ROW},
        infinite={"x": InfinitePolicy.CLIP},
        sentinel_is_missing={"z": True},
    )


def test_round_trip_json() -> None:
    c = choices()
    assert HandlingChoices.from_dict(json.loads(json.dumps(c.to_dict()))) == c


def test_defaults_are_the_spec_defaults() -> None:
    c = HandlingChoices()
    assert c.missing_policy("anything") == MissingPolicy.EXCLUDE  # V5
    assert c.infinite_policy("anything") == InfinitePolicy.MISSING  # V6
    assert c.sentinel_is_missing.get("anything", False) is False  # V7: keep until confirmed


def _fixture() -> tuple:  # type: ignore[type-arg]
    n = 200
    labels = ["1", "0"] * (n // 2)
    x = [f"{i % 17 * 0.1:.2f}" for i in range(n)]
    x[0], x[1], x[2] = "", "inf", "N/A"
    z = [f"{(i * 7) % 23 * 0.5:.2f}" for i in range(n)]
    for i in range(3, n, 15):
        z[i] = "-999"
    z[4] = "null"
    return table(labels, x=x, z=z)


def test_summary_lists_choices() -> None:
    t, m = _fixture()
    rows = {r["feature"]: r for r in handling_summary(t, m, choices())}
    assert rows["x"]["missing"] == {"policy": "impute_median", "cells": 1}
    assert rows["x"]["infinite"] == {"policy": "clip", "cells": 1}
    assert rows["x"]["non_numeric"] == {"policy": "missing", "cells": 1}
    assert rows["z"]["sentinel"] == {"value": -999.0, "treated_as_missing": True, "cells": 14}
    assert rows["z"]["missing"] == {"policy": "drop_row", "cells": 1}
    assert rows["x"]["sentinel"] is None


def test_summary_with_defaults() -> None:
    t, m = _fixture()
    rows = {r["feature"]: r for r in handling_summary(t, m, HandlingChoices())}
    assert rows["x"]["missing"]["policy"] == "exclude"
    assert rows["x"]["infinite"]["policy"] == "missing"
    assert rows["z"]["sentinel"]["treated_as_missing"] is False


def test_changing_a_choice_changes_the_fingerprint() -> None:
    t, m = _fixture()
    s = detect_sentinels(t, m)
    a = prepare(t, m, HandlingChoices(), s).fingerprint
    b = prepare(t, m, HandlingChoices(missing={"x": MissingPolicy.DROP_ROW}), s).fingerprint
    assert a != b
    assert a == prepare(t, m, HandlingChoices(), s).fingerprint
