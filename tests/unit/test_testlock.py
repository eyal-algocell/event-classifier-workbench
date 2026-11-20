"""M5-T08: test-set lock and evaluation log (REQ-7.4-01..03, REQ-6.4-04)."""

from __future__ import annotations

import datetime as dt
import inspect

import pytest

from ecw.core.testlock import REPEAT_WARNING, TestLock


def clock_from(times: list[str]):  # type: ignore[no-untyped-def]
    it = iter(times)
    return lambda: dt.datetime.fromisoformat(next(it))


def test_log_and_warning() -> None:
    lock = TestLock(clock=clock_from(["2026-11-20T10:00:00", "2026-11-20T11:00:00"]))
    r1 = lock.evaluate("youden on f1", {"t": 1.5}, lambda: {"tpr": 0.9}, split_version=1)
    assert r1["tpr"] == 0.9 and lock.count == 1
    assert (
        lock.warning
        == REPEAT_WARNING
        == ("Repeated test evaluations bias the result. Use validation to compare options.")
    )
    assert isinstance(lock.entries, tuple)
    e = lock.entries[0]
    assert (e.n, e.config_name, e.split_version, e.timestamp.hour) == (1, "youden on f1", 1, 10)


def test_second_evaluation_warns() -> None:
    lock = TestLock(clock=clock_from(["2026-11-20T10:00:00", "2026-11-20T10:05:00"]))
    first = lock.evaluate("cfg", {}, lambda: {"tpr": 0.9}, split_version=1)
    second = lock.evaluate("cfg", {}, lambda: {"tpr": 0.91}, split_version=1)
    assert "test_reused" not in first.get("warnings", [])
    assert "test_reused" in second["warnings"]
    assert lock.count == 2  # the same named configuration is logged twice


def test_name_required() -> None:
    with pytest.raises(ValueError, match="name"):
        TestLock().evaluate("  ", {}, dict, split_version=1)


def test_no_unlogged_access_to_results() -> None:
    public = {n for n, _ in inspect.getmembers(TestLock) if not n.startswith("_")}
    assert public <= {
        "evaluate",
        "entries",
        "count",
        "warning",
        "to_json",
        "from_json",
        "clock",
        "for_version",
    }


def test_round_trip_preserves_order() -> None:
    lock = TestLock(clock=clock_from(["2026-11-20T10:00:00", "2026-11-20T12:00:00"]))
    lock.evaluate("a", {"x": 1}, lambda: {"tpr": 0.5}, split_version=1)
    lock.evaluate("b", {"x": 2}, lambda: {"tpr": 0.6}, split_version=2)
    back = TestLock.from_json(lock.to_json())
    assert [e.config_name for e in back.entries] == ["a", "b"]
    assert back.entries[1].timestamp == lock.entries[1].timestamp
    assert back.entries[0].results == {"tpr": 0.5}
