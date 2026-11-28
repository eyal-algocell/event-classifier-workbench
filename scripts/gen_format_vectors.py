"""Generate extra formatting vectors from the Python formatter (ecw.core.format) for the
frontend formatter test: exact binary ties, carries, tiny and huge values, and seeded
random values. The Python implementation is the oracle for the TypeScript one (N44)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from ecw.core.format import (
    format_ci,
    format_count,
    format_rate,
    format_threshold,
    operating_point_sentence,
)

OUT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "format_vectors_generated.json"


def main() -> None:
    rng = np.random.default_rng(20261122)
    rates = [
        0.125,
        0.0125,
        0.00125,
        0.5,
        0.995,
        0.9995,
        0.99949,
        0.0005,
        0.00095,
        1e-9,
        0.000999,
        0.333333,
        0.6666666,
        0.2345,
        0.0625,
        0.03125,
    ]
    rates += [float(v) for v in rng.random(150)]
    rates += [float(10 ** rng.uniform(-7, 0)) for _ in range(150)]
    out: dict[str, list[dict[str, object]]] = {
        "rate": [],
        "ci": [],
        "count": [],
        "threshold": [],
        "sentence": [],
    }
    for v in rates:
        out["rate"].append(
            {"value": v, "guided": format_rate(v, "guided"), "expert": format_rate(v, "expert")}
        )
    for _ in range(80):
        lo, hi = sorted(float(x) for x in rng.random(2))
        out["ci"].append(
            {
                "low": lo,
                "high": hi,
                "guided": format_ci(lo, hi, "guided"),
                "expert": format_ci(lo, hi, "expert"),
            }
        )
    for v in [0, 7, 999, 1000, 123456789, *[int(x) for x in rng.integers(0, 10**9, 30)]]:
        out["count"].append({"value": v, "text": format_count(v)})
    vals = sorted({round(float(x), int(rng.integers(0, 6))) for x in rng.normal(0, 50, 400)})
    for i in range(1, len(vals) - 1):
        t = (vals[i - 1] + vals[i]) / 2
        out["threshold"].append(
            {
                "value": t,
                "low": vals[i - 1],
                "high": vals[i],
                "text": format_threshold(t, vals[i - 1], vals[i]),
            }
        )
    for t in (math.inf, -math.inf, 1e-300, 123456789.0, 1.5e-7):
        out["threshold"].append(
            {
                "value": t if math.isfinite(t) else str(t),
                "low": None,
                "high": None,
                "text": format_threshold(t),
            }
        )
    for _ in range(60):
        tpr, fpr = (float(x) for x in rng.random(2))
        out["sentence"].append({"tpr": tpr, "fpr": fpr, "text": operating_point_sentence(tpr, fpr)})
    # LF on every OS: the freshness test compares bytes
    OUT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
