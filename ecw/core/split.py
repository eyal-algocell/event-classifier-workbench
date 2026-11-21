"""Train / Validation / Test splitting (spec §7.1–7.2).

Every threshold or model is fitted on Train, tuned on Validation and reported once on
Test. All random modes draw from the session seed.

- stratified (default): each part keeps the true/false ratio; class counts per part are
  within ±1 of the exact proportion (largest-remainder allocation, P12);
- random: part sizes within ±1 of the exact proportion;
- grouped: whole groups go to one part (P13); groups are stratified by their majority
  class so prevalence stays similar across parts;
- k-fold: stratified (or grouped) folds over Train ∪ Validation; Test is held out.

Time-ordered and manual modes are planned for v2 (spec §16).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ecw.core.exceptions import EcwError
from ecw.core.rng import rng_for

PART_NAMES = ("Train", "Validation", "Test")
SNAP = 5  # percent


class NotInThisVersion(EcwError, ValueError):
    """A split mode planned for a later release (spec §16)."""

    code = "not_in_this_version"
    action = "Use a stratified, random or grouped split."


class GroupColumnRequired(EcwError, ValueError):
    """Grouped splits need a mapped group column."""

    code = "group_column_required"
    action = "Map a group column (e.g. clip or drive ID) on the Load screen."


class SplitMode(StrEnum):
    STRATIFIED = "stratified"
    RANDOM = "random"
    GROUPED = "grouped"
    TIME_ORDERED = "time_ordered"
    MANUAL = "manual"


V2_MODES = {SplitMode.TIME_ORDERED: "Time-ordered", SplitMode.MANUAL: "Manual"}


@dataclass(frozen=True)
class SplitConfig:
    mode: SplitMode = SplitMode.STRATIFIED
    train: float = 60
    validation: float = 20
    test: float = 20
    seed: int = 20261120
    k: int | None = None  # k-fold CV over Train ∪ Validation when set

    def __post_init__(self) -> None:
        parts = (self.train, self.validation, self.test)
        if not all(math.isfinite(p) for p in parts):
            raise ValueError("shares must be finite numbers")
        if self.k is not None and (not isinstance(self.k, int) or self.k < 2):
            raise ValueError("k must be a whole number of folds, at least 2")
        if any(p <= 0 for p in parts):
            raise ValueError("every part needs a positive share")
        if abs(sum(parts) - 100) > 1e-9:
            raise ValueError(f"the three shares must add up to 100, not {sum(parts):g}")

    @classmethod
    def from_dividers(cls, first: float, second: float, **kw: Any) -> SplitConfig:
        """Divider positions (fractions of the bar) snapped to 5% steps (spec §7.2)."""
        a = round(first * 100 / SNAP) * SNAP
        b = round(second * 100 / SNAP) * SNAP
        return cls(train=a, validation=b - a, test=100 - b, **kw)

    @property
    def shares(self) -> tuple[float, float, float]:
        return (self.train / 100, self.validation / 100, self.test / 100)

    def to_json(self) -> dict[str, Any]:
        return {
            "mode": self.mode.value,
            "train": self.train,
            "validation": self.validation,
            "test": self.test,
            "seed": self.seed,
            "k": self.k,
        }

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> SplitConfig:
        return cls(
            SplitMode(d["mode"]), d["train"], d["validation"], d["test"], int(d["seed"]), d.get("k")
        )


@dataclass(frozen=True)
class SplitResult:
    config: SplitConfig
    assignment: NDArray[np.int8]  # 0 Train, 1 Validation, 2 Test, per dataset row

    def mask(self, part: int) -> NDArray[np.bool_]:
        return np.asarray(self.assignment == part)


def allocate(n: int, shares: tuple[float, ...]) -> NDArray[np.int64]:
    """Largest-remainder allocation of n items to parts (each within ±1 of exact)."""
    exact = np.asarray(shares) * n
    base = np.floor(exact).astype(np.int64)
    rest = n - int(base.sum())
    order = np.argsort(-(exact - base), kind="stable")
    base[order[:rest]] += 1
    return np.asarray(base, dtype=np.int64)


def _assign(indices: NDArray[np.int64], counts: NDArray[np.int64], out: NDArray[np.int8]) -> None:
    start = 0
    for part, c in enumerate(counts):
        out[indices[start : start + c]] = part
        start += c


def split(
    config: SplitConfig, y: NDArray[np.int8], *, groups: NDArray[np.int64] | None = None
) -> SplitResult:
    if config.mode in V2_MODES:
        raise NotInThisVersion(f"{V2_MODES[config.mode]} split is not available in this version.")
    y = np.asarray(y)
    n = len(y)
    out = np.full(n, -1, dtype=np.int8)
    rng = rng_for(config.seed, "split", config.mode.value)
    if config.mode == SplitMode.STRATIFIED:
        for cls in (0, 1):
            idx = rng.permutation(np.flatnonzero(y == cls))
            _assign(idx, allocate(len(idx), config.shares), out)
    elif config.mode == SplitMode.RANDOM:
        _assign(rng.permutation(n), allocate(n, config.shares), out)
    elif config.mode == SplitMode.GROUPED:
        if groups is None:
            raise GroupColumnRequired(
                "Map a group column (e.g. clip or drive ID) to split by group."
            )
        _grouped(np.asarray(groups), y, config.shares, rng, out)
    return SplitResult(config, out)


def _grouped(
    groups: NDArray[np.int64],
    y: NDArray[np.int8],
    shares: tuple[float, float, float],
    rng: np.random.Generator,
    out: NDArray[np.int8],
) -> None:
    uniq, member = np.unique(groups, return_inverse=True)
    sizes = np.bincount(member)
    positives = np.bincount(member, weights=(y == 1))
    majority = (positives * 2 > sizes).astype(int)
    target = np.asarray(shares)
    for stratum in (0, 1):
        gids = rng.permutation(np.flatnonzero(majority == stratum))
        filled = np.zeros(3)
        total = sizes[gids].sum()
        part_of = np.empty(len(uniq), dtype=np.int8)
        for g in gids:
            # Put the next group where the part is furthest below its row target.
            deficit = target * total - filled
            p = int(np.argmax(deficit))
            part_of[g] = p
            filled[p] += sizes[g]
        sel = np.isin(member, gids)
        out[sel] = part_of[member[sel]]


def kfold(
    result: SplitResult,
    y: NDArray[np.int8],
    k: int,
    *,
    groups: NDArray[np.int64] | None = None,
    seed: int,
) -> list[tuple[NDArray[np.int64], NDArray[np.int64]]]:
    """k folds over Train ∪ Validation as (fit indices, held-out indices); Test excluded."""
    pool = np.flatnonzero(result.assignment != 2)
    y = np.asarray(y)
    minority = int(min((y[pool] == 0).sum(), (y[pool] == 1).sum()))
    if k < 2 or k > minority:
        raise ValueError(f"k must be between 2 and {minority} (the smaller class), got {k}")
    rng = rng_for(seed, "kfold", str(k))
    fold = np.full(len(y), -1, dtype=np.int64)
    if groups is None:
        for cls in (0, 1):
            idx = rng.permutation(pool[y[pool] == cls])
            fold[idx] = np.arange(len(idx)) % k
    else:
        g = np.asarray(groups)
        gids_all = np.unique(g[pool])
        if k > len(gids_all):
            raise ValueError(f"k = {k} folds need at least {k} groups; there are {len(gids_all)}")
        # Stratify groups by majority class, then deal each stratum's groups to the fold
        # with the fewest rows so far (as the grouped split does).
        load = np.zeros(k)
        for stratum in (1, 0):
            members = [
                gid
                for gid in gids_all
                if (2 * (y[pool][g[pool] == gid] == 1).sum() > (g[pool] == gid).sum())
                == (stratum == 1)
            ]
            fold_rows = np.zeros(k)
            for gid in rng.permutation(np.array(members, dtype=gids_all.dtype)):
                rows = pool[g[pool] == gid]
                f = int(np.lexsort((load, fold_rows))[0])
                fold[rows] = f
                fold_rows[f] += len(rows)
                load[f] += len(rows)
        for f in range(k):
            held = y[pool[fold[pool] == f]]
            if not ((held == 1).any() and (held == 0).any()):
                raise ValueError(
                    f"grouped fold {f + 1} has events of only one class; "
                    "use fewer folds or a non-grouped CV"
                )
    return [(pool[fold[pool] != f], pool[fold[pool] == f]) for f in range(k)]


def part_summary(result: SplitResult, y: NDArray[np.int8]) -> list[dict[str, Any]]:
    """Per part: rows, true and false counts, prevalence (spec §7.2)."""
    out = []
    for part, name in enumerate(PART_NAMES):
        mask = result.assignment == part
        pos, neg = int((mask & (y == 1)).sum()), int((mask & (y != 1)).sum())
        rows = pos + neg
        out.append(
            {
                "name": name,
                "rows": rows,
                "positives": pos,
                "negatives": neg,
                "prevalence": pos / rows if rows else float("nan"),
            }
        )
    return out


def part_histograms(
    result: SplitResult, x: NDArray[np.float64], y: NDArray[np.int8]
) -> dict[str, Any]:
    """Class-conditional histograms of one feature for each part, on one set of bins."""
    from ecw.core.profile import bin_edges

    ok = ~np.isnan(x)
    edges = bin_edges(x[ok])
    parts = []
    for part, name in enumerate(PART_NAMES):
        m = ok & (result.assignment == part)
        parts.append(
            {
                "name": name,
                "pos": np.histogram(x[m & (y == 1)], bins=edges)[0].tolist(),
                "neg": np.histogram(x[m & (y != 1)], bins=edges)[0].tolist(),
            }
        )
    return {"edges": [float(e) for e in edges], "parts": parts}
