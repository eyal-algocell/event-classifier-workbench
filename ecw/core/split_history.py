"""Split versions (spec §7.4).

Confirming a split before any test evaluation replaces the active version (with a new
number). Once a test evaluation exists on the active version, a new split becomes a new
version and the old one, with its log entries, stays as it was. Versions are never
deleted.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ecw.core.split import SplitResult
from ecw.core.testlock import TestLock


@dataclass(frozen=True)
class SplitVersion:
    number: int
    result: SplitResult


@dataclass
class SplitHistory:
    _versions: list[SplitVersion] = field(default_factory=list)
    _active: int | None = None  # number of the active version; undo moves it (N27)

    @property
    def versions(self) -> tuple[SplitVersion, ...]:
        return tuple(self._versions)

    @property
    def active(self) -> SplitVersion:
        if self._active is None:
            raise LookupError("no split has been confirmed")
        return self.get(self._active)

    def get(self, number: int) -> SplitVersion:
        for v in self._versions:
            if v.number == number:
                return v
        raise LookupError(f"there is no split version {number}")

    def activate(self, number: int) -> SplitVersion:
        """Make an existing version active (undo / redo). Versions are never removed."""
        version = self.get(number)
        self._active = number
        return version

    def confirm(self, result: SplitResult, lock: TestLock) -> SplitVersion:
        number = max((v.number for v in self._versions), default=0) + 1
        version = SplitVersion(number, result)
        current = self._active
        replaceable = (
            current is not None
            and self._versions
            and self._versions[-1].number == current
            and not lock.for_version(current)
        )
        if replaceable:
            self._versions[-1] = version  # nothing evaluated on it: replace
        else:
            self._versions.append(version)
        self._active = number
        return version

    def evaluate(
        self,
        lock: TestLock,
        config_name: str,
        config: dict[str, Any],
        evaluator: Callable[[], dict[str, Any]],
    ) -> dict[str, Any]:
        """Evaluate on Test, logged against the active split version."""
        return lock.evaluate(config_name, config, evaluator, split_version=self.active.number)
