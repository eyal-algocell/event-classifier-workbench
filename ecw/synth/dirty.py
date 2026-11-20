"""D13 dirty_data: D02 plus every defect the validator must catch (spec §12.2, E1).

Each defect is injected into cells no other defect touches, and the generator records
what it injected. The truth file therefore states exactly what a correct validator
reports, independent of the validator itself.

Cells are stored as they would appear in a file: numbers as floats, defects as the
strings a user's export would contain ("", "NaN", "null", "N/A", "inf", "-inf").
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ecw.synth.gaussian import D02_DPRIMES, d02_name, gaussian_feature_truth
from ecw.synth.registry import LABEL, register

Result = tuple[pd.DataFrame, dict[str, Any]]

MISSING_PER_COLUMN = 0.03  # 3% NaN-like cells per feature
INF_PER_COLUMN = 0.005  # 0.5% ±inf per feature
SENTINEL_COLUMN, SENTINEL_VALUE, SENTINEL_SHARE = "f_d15", -999.0, 0.06
NA_COLUMN, NA_COUNT = "f_d20", 20
CONSTANT_COLUMN = "calib_const"
MISSING_LABELS = 2
DUPLICATES = 15
MISSING_TOKENS = ("", "NaN", "null")
POS_LABELS = ("Yes", "yes", "YES")
NEG_LABELS = ("no", "No", "NO")


@register(
    "D13", "dirty_data", n=2000, prevalence=0.5, demonstrates="Validation and handling choices"
)
def d13(rng: np.random.Generator, n_pos: int, n_neg: int, /) -> Result:
    n = n_pos + n_neg
    features = [d02_name(d) for d in D02_DPRIMES]
    y = np.concatenate([np.ones(n_pos, dtype=np.int64), np.zeros(n_neg, dtype=np.int64)])
    values = {
        name: np.where(y == 1, rng.normal(d, 1.0, n), rng.normal(0.0, 1.0, n))
        for name, d in zip(features, D02_DPRIMES, strict=True)
    }
    cells: dict[str, list[object]] = {k: [float(v) for v in values[k]] for k in features}
    cells[CONSTANT_COLUMN] = [1.0] * n
    labels: list[str] = [str(rng.choice(POS_LABELS if label == 1 else NEG_LABELS)) for label in y]

    # Rows kept free of defects: duplicate sources and missing-label rows.
    reserved = rng.choice(n, size=DUPLICATES + MISSING_LABELS, replace=False)
    dup_sources, missing_label_rows = reserved[:DUPLICATES], reserved[DUPLICATES:]
    open_rows = np.setdiff1d(np.arange(n), reserved)

    used: dict[str, set[int]] = {k: set() for k in features}

    def take(col: str, k: int) -> list[int]:
        free = np.array([r for r in open_rows if r not in used[col]])
        picked = [int(r) for r in rng.choice(free, size=k, replace=False)]
        used[col].update(picked)
        return picked

    n_missing, n_inf = round(MISSING_PER_COLUMN * n), round(INF_PER_COLUMN * n)
    for col in features:
        rows = take(col, n_missing)
        # Every token appears: cycle through them, then shuffle the assignment.
        tokens = [MISSING_TOKENS[i % len(MISSING_TOKENS)] for i in range(n_missing)]
        for r, tok in zip(rows, rng.permutation(np.array(tokens, dtype=object)), strict=True):
            cells[col][r] = str(tok)
        signs = ["inf", "-inf"] * (n_inf // 2) + ["inf"] * (n_inf % 2)
        for r, tok in zip(
            take(col, n_inf), rng.permutation(np.array(signs, dtype=object)), strict=True
        ):
            cells[col][r] = str(tok)
    n_sentinel = round(SENTINEL_SHARE * n)
    for r in take(SENTINEL_COLUMN, n_sentinel):
        cells[SENTINEL_COLUMN][r] = SENTINEL_VALUE
    for r in take(NA_COLUMN, NA_COUNT):
        cells[NA_COLUMN][r] = "N/A"
    for r in missing_label_rows:
        labels[int(r)] = ""

    frame = pd.DataFrame({**cells, LABEL: labels}, dtype=object)
    frame = pd.concat([frame, frame.iloc[dup_sources]], ignore_index=True)

    findings: dict[str, dict[str, Any]] = {
        "V2": {"fires": False},
        "V3": {"fires": False},
        "V4": {"fires": True, "rows": MISSING_LABELS},
        "V5": {"fires": True, "columns": dict.fromkeys(features, n_missing)},
        "V6": {"fires": True, "columns": dict.fromkeys(features, n_inf)},
        "V7": {"fires": True, "columns": {SENTINEL_COLUMN: n_sentinel}, "value": SENTINEL_VALUE},
        "V8": {"fires": True, "columns": {NA_COLUMN: NA_COUNT}},
        "V9": {"fires": True, "columns": [CONSTANT_COLUMN]},
        "V10": {"fires": True, "rows": DUPLICATES, "count_convention": "extra_copies"},
        "V11": {"fires": False},
        "V12": {"fires": False},
    }
    truth = {
        "features": {
            name: gaussian_feature_truth(d) for name, d in zip(features, D02_DPRIMES, strict=True)
        },
        "label_values": {"positive": list(POS_LABELS), "negative": list(NEG_LABELS)},
        "expected": {
            "findings": findings,
            "warnings": sorted(r for r, f in findings.items() if f["fires"]),
        },
    }
    return frame, truth
