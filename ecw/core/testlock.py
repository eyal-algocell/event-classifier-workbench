"""Test-set lock and evaluation log (spec §7.4).

Test results exist only as the return value of :meth:`TestLock.evaluate`, which logs a
named configuration, the time and the split version before handing them back. There is
no other way to obtain Test-part numbers. The log is append-only and is part of every
report.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

REPEAT_WARNING = "Repeated test evaluations bias the result. Use validation to compare options."


@dataclass(frozen=True)
class TestEvaluation:
    __test__ = False  # not a pytest test class

    n: int
    timestamp: dt.datetime
    config_name: str
    config: dict[str, Any]
    split_version: int
    results: dict[str, Any]


@dataclass
class TestLock:
    __test__ = False

    clock: Callable[[], dt.datetime] = field(default=lambda: dt.datetime.now(dt.UTC))
    _entries: list[TestEvaluation] = field(default_factory=list)

    @property
    def entries(self) -> tuple[TestEvaluation, ...]:
        return tuple(self._entries)

    @property
    def count(self) -> int:
        return len(self._entries)

    @property
    def warning(self) -> str | None:
        return REPEAT_WARNING if self._entries else None

    def evaluate(
        self,
        config_name: str,
        config: dict[str, Any],
        evaluator: Callable[[], dict[str, Any]],
        *,
        split_version: int,
    ) -> dict[str, Any]:
        """Run ``evaluator`` on the Test part, log it, and return its results."""
        if not config_name.strip():
            raise ValueError("a test evaluation needs a configuration name")
        results = dict(evaluator())
        if self._entries:
            results["warnings"] = [*results.get("warnings", []), "test_reused"]
        self._entries.append(
            TestEvaluation(
                len(self._entries) + 1,
                self.clock(),
                config_name.strip(),
                dict(config),
                split_version,
                dict(results),
            )
        )
        return results

    def for_version(self, version: int) -> tuple[TestEvaluation, ...]:
        return tuple(e for e in self._entries if e.split_version == version)

    def to_json(self) -> list[dict[str, Any]]:
        return [
            {
                "n": e.n,
                "timestamp": e.timestamp.isoformat(),
                "config_name": e.config_name,
                "config": e.config,
                "split_version": e.split_version,
                "results": e.results,
            }
            for e in self._entries
        ]

    @classmethod
    def from_json(cls, data: list[dict[str, Any]]) -> TestLock:
        lock = cls()
        lock._entries = [
            TestEvaluation(
                d["n"],
                dt.datetime.fromisoformat(d["timestamp"]),
                d["config_name"],
                d["config"],
                d["split_version"],
                d["results"],
            )
            for d in data
        ]
        return lock
