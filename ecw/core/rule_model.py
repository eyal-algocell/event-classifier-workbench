"""Rule models: OR of AND-clauses over feature conditions (spec §8.1, §8.5).

Produced by the decision tree (via its positive leaves) and by the two-feature rule
search. A comparison with a missing value is false, unless the model carries Train
medians to impute first (trees do; N35).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ecw.core.format import format_threshold

OPS = ("<", "<=", ">", ">=")
_SHOW = {"<": "<", "<=": "≤", ">": ">", ">=": "≥"}
_READ = {"<": "<", "≤": "<=", ">": ">", "≥": ">=", "<=": "<=", ">=": ">="}


@dataclass(frozen=True)
class Condition:
    feature: str
    op: str
    threshold: float

    def __post_init__(self) -> None:
        if self.op not in OPS:
            raise ValueError(f"unknown comparison {self.op!r}")

    def holds(self, x: NDArray[np.float64]) -> NDArray[np.bool_]:
        with np.errstate(invalid="ignore"):
            out = {
                "<": x < self.threshold,
                "<=": x <= self.threshold,
                ">": x > self.threshold,
                ">=": x >= self.threshold,
            }[self.op]
        return np.asarray(out & ~np.isnan(x))

    def text(self) -> str:
        return f"{self.feature} {_SHOW[self.op]} {format_threshold(self.threshold)}"


@dataclass(frozen=True)
class RuleModel:
    clauses: tuple[tuple[Condition, ...], ...]
    features: tuple[str, ...]
    impute: dict[str, float] | None = field(default=None, compare=False)

    def __init__(
        self,
        clauses: Any,
        features: tuple[str, ...] | list[str],
        impute: dict[str, float] | None = None,
    ) -> None:
        object.__setattr__(self, "clauses", tuple(tuple(c) for c in clauses))
        object.__setattr__(self, "features", tuple(features))
        object.__setattr__(self, "impute", impute)

    def predict(self, X: NDArray[np.float64]) -> NDArray[np.bool_]:
        X = np.asarray(X, dtype=np.float64)
        cols = {f: X[:, j] for j, f in enumerate(self.features)}
        if self.impute:
            cols = {
                f: np.where(np.isnan(v), self.impute.get(f, np.nan), v) for f, v in cols.items()
            }
        out = np.zeros(len(X), dtype=bool)
        for clause in self.clauses:
            hit = np.ones(len(X), dtype=bool)
            for cond in clause:
                hit &= cond.holds(cols[cond.feature])
            out |= hit
        return out

    def text(self) -> str:
        if not self.clauses:
            return "IF never THEN true"
        parts = [" AND ".join(c.text() for c in clause) for clause in self.clauses]
        body = parts[0] if len(parts) == 1 else " OR ".join(f"({p})" for p in parts)
        return f"IF {body} THEN true"

    @classmethod
    def parse(cls, text: str, features: tuple[str, ...]) -> RuleModel:
        m = re.fullmatch(r"IF (.+) THEN true", text.strip())
        if not m:
            raise ValueError(f"not a rule: {text!r}")
        clauses = []
        for part in re.split(r"\s+OR\s+", m.group(1)):
            conds = []
            for c in re.split(r"\s+AND\s+", part.strip().strip("()")):
                cm = re.fullmatch(r"(.+?)\s+(<=|>=|<|>|≤|≥)\s+(\S+)", c.strip())
                if not cm:
                    raise ValueError(f"not a condition: {c!r}")
                value = math.inf if cm.group(3) == "∞" else float(cm.group(3).replace("−", "-"))
                conds.append(Condition(cm.group(1), _READ[cm.group(2)], value))
            clauses.append(conds)
        return cls(clauses, features)
