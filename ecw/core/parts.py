"""Which data each screen uses by default (spec §7.5).

Thresholds and models are chosen on Train and shown on Train and Validation. Test-part
numbers are only available through the test lock (``ecw.core.testlock``); asking for
them here raises :class:`TestLocked`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

import numpy as np
from numpy.typing import NDArray

from ecw.core.exceptions import EcwError
from ecw.core.profile import DATA_PART_LABEL
from ecw.core.split import SplitResult


class TestLocked(EcwError, PermissionError):
    code = "test_locked"
    action = "Use 'Evaluate on test' on the Models screen when the configuration is final."
    status = 423
    __test__ = False

    def __init__(self) -> None:
        super().__init__("Test results are shown only through 'Evaluate on test'.")


class Screen(StrEnum):
    PROFILE = "profile"
    SINGLE_FEATURE = "single_feature"
    MODELS = "models"


@dataclass(frozen=True)
class PartResolution:
    fit: NDArray[np.bool_]  # rows a threshold or model is chosen / fitted on
    tune: NDArray[np.bool_] | None  # rows hyperparameters are chosen on (models)
    report: list[tuple[str, NDArray[np.bool_]]]  # parts whose metrics are shown
    label: str
    warnings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def resolve(
    screen: Screen,
    *,
    n_rows: int,
    split: SplitResult | None = None,
    part: str | None = None,
    band: bool = False,
) -> PartResolution:
    if part == "test" and screen != Screen.PROFILE:
        raise TestLocked()
    everything = np.ones(n_rows, dtype=bool)
    if screen == Screen.PROFILE or split is None:
        label = DATA_PART_LABEL if screen == Screen.PROFILE else "all data"
        warnings = [] if screen == Screen.PROFILE else ["in_sample"]
        notes = ["unconfirmed_band"] if band and split is None else []
        return PartResolution(everything, None, [("All data", everything)], label, warnings, notes)
    train, validation = split.mask(0), split.mask(1)
    if screen == Screen.SINGLE_FEATURE:
        return PartResolution(
            train, None, [("Train", train), ("Validation", validation)], "threshold chosen on Train"
        )
    return PartResolution(
        train, validation, [("Validation", validation)], "fitted on Train, tuned on Validation"
    )
