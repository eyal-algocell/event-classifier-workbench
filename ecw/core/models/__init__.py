"""Model families (spec §8.1). Each family fits in standardized feature space and returns a
:class:`LinearFit` (linear families) or a rule model; ``ecw.core.deploy`` turns linear fits
into the deployable original-unit form."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True)
class LinearFit:
    family: str
    coef: NDArray[np.float64]  # in standardized (preprocessed) feature space
    intercept: float
    settings: dict[str, object] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()

    @property
    def nonzero(self) -> list[int]:
        return [int(i) for i in np.flatnonzero(self.coef != 0)]

    def decision(self, Z: NDArray[np.float64]) -> NDArray[np.float64]:
        return np.asarray(Z @ self.coef + self.intercept, dtype=np.float64)
