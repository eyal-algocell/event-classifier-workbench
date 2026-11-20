"""Monte Carlo expectation of scikit-learn's average precision on D05 at n = 10,000.

S17 compares the engine's AP with "Monte Carlo truth". At 100 positives the estimator
is biased upward relative to the population AP, so the truth file stores both. This
script produced the constants in ecw/synth/combine.py (D05_AP_MC); rerun it to check.
"""

from __future__ import annotations

import math

import numpy as np
from sklearn.metrics import average_precision_score

from ecw.synth import generate

REPLICATIONS = 5000
FIRST_SEED = 1_000_000


def main() -> None:
    values = []
    for i in range(REPLICATIONS):
        ds = generate("D05", seed=FIRST_SEED + i)
        values.append(average_precision_score(ds.frame["label"], ds.frame["f1"]))
    v = np.asarray(values)
    se = float(v.std(ddof=1) / math.sqrt(len(v)))
    print(f"mean={v.mean():.6f} sd={v.std(ddof=1):.6f} se={se:.6f} reps={len(v)}")


if __name__ == "__main__":
    main()
