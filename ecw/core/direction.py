"""Direction of a single-feature rule (spec §5.1 "Direction").

By default the AUC is computed for x >= t; if it is below 0.5 the rule switches to
x <= t and shows a badge. The user can lock a direction. Ranking always uses the
direction-corrected AUC, max(AUC, 1 − AUC), and labels it as such.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from ecw.core.roc import Direction, auc, confusion_curve

Lock = Literal["auto", "upper", "lower"]
LOWER_BADGE = "direction: lower is positive"


@dataclass(frozen=True)
class DirectionResult:
    direction: Direction
    auc_upper: float  # AUC of the rule x >= t
    corrected_auc: float  # max(AUC, 1 - AUC)
    auto: bool
    badge: str | None
    corrected_auc_label: str = "direction-corrected"


def resolve_direction(
    x: NDArray[np.float64], y: NDArray[np.int8], lock: Lock = "auto"
) -> DirectionResult:
    if lock not in ("auto", "upper", "lower"):
        raise ValueError(f"lock must be 'auto', 'upper' or 'lower', got {lock!r}")
    a = auc(confusion_curve(x, y, "upper"))
    direction: Direction = ("lower" if a < 0.5 else "upper") if lock == "auto" else lock
    return DirectionResult(
        direction=direction,
        auc_upper=a,
        corrected_auc=max(a, 1.0 - a),
        auto=lock == "auto",
        badge=LOWER_BADGE if direction == "lower" else None,
    )
