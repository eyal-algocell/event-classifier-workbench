"""Linear discriminant analysis with shrinkage (spec §8.1). The score is the log posterior
odds, so it can be read as a probability."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis

from ecw.core.models import LinearFit


def fit_lda(
    Z: NDArray[np.float64], y: NDArray[np.int8], *, shrinkage: str | float = "auto"
) -> LinearFit:
    model = LinearDiscriminantAnalysis(solver="lsqr", shrinkage=shrinkage).fit(Z, y)
    return LinearFit(
        "lda",
        np.asarray(model.coef_[0], dtype=np.float64),
        float(model.intercept_[0]),
        {"shrinkage": shrinkage},
    )
