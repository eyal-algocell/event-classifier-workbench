"""Split versions (spec §7.4).

Confirming a split before any test evaluation replaces the active version (with a new
number). Once a test evaluation exists on the active version, a new split becomes a new
version and the old one, with its log entries, stays as it was. Versions are never
deleted.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ecw.core.split import SplitResult
from ecw.core.testlock import TestLock


@dataclass(frozen=True)
class SplitVersion:
    number: int
    result: SplitResult


@dataclass
class SplitHistory:
    _versions: list[SplitVersion] = field(default_factory=list)

    @property
    def versions(self) -> tuple[SplitVersion, ...]:
        return tuple(self._versions)

    @property
    def active(self) -> SplitVersion:
        if not self._versions:
            raise LookupError("no split has been confirmed")
        return self._versions[-1]

    def get(self, number: int) -> SplitVersion:
        return next(v for v in self._versions if v.number == number)

    def confirm(self, result: SplitResult, lock: TestLock) -> SplitVersion:
        number = self._versions[-1].number + 1 if self._versions else 1
        version = SplitVersion(number, result)
        if self._versions and not lock.for_version(self._versions[-1].number):
            self._versions[-1] = version  # nothing evaluated on it: replace
        else:
            self._versions.append(version)
        return version
