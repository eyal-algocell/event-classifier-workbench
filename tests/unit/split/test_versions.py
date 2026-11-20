"""M5-T09: split versions (REQ-7.4-04)."""

from __future__ import annotations

import numpy as np

from ecw.core.split import SplitConfig, split
from ecw.core.split_history import SplitHistory
from ecw.core.testlock import TestLock

Y = np.array([0, 1] * 100, dtype=np.int8)


def test_new_version_after_evaluation() -> None:
    h, lock = SplitHistory(), TestLock()
    v1 = h.confirm(split(SplitConfig(seed=1), Y), lock)
    assert v1.number == 1
    v2 = h.confirm(split(SplitConfig(seed=2), Y), lock)  # no evaluation yet: replaces
    assert v2.number == 2 and [v.number for v in h.versions] == [2]
    lock.evaluate("cfg", {}, lambda: {"tpr": 1.0}, split_version=h.active.number)
    first_assignment = h.active.result.assignment.copy()
    v3 = h.confirm(split(SplitConfig(seed=3), Y), lock)
    assert v3.number == 3 and [v.number for v in h.versions] == [2, 3]
    assert np.array_equal(h.get(2).result.assignment, first_assignment)
    assert lock.entries[0].split_version == 2
    assert lock.for_version(2) == lock.entries


def test_append_only() -> None:
    public = {n for n in dir(SplitHistory) if not n.startswith("_")}
    assert not public & {"delete", "remove", "pop", "clear"}
