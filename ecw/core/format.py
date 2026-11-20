"""Number formatting shared by the UI, the report and generated sentences (spec §10.3).

- Rates: guided mode shows percentages with one decimal (91.3%), expert mode decimals
  with three significant digits (0.913). A non-zero rate below 0.1% keeps one
  significant digit in guided mode (0.04%), so it never reads as zero.
- Confidence intervals: in brackets, in the same units as the rate: [88.1, 94.0].
- Counts: thousands separators.
- Thresholds: the shortest rounding of the threshold that stays within 5% of the gap to
  its neighbouring unique values, so it always separates them and is close to the exact
  midpoint.
- Undefined values (NaN): an em dash.

The frontend formatter must give identical strings; both are tested against
tests/fixtures/format_cases.json.
"""

from __future__ import annotations

import math
from typing import Literal

Mode = Literal["guided", "expert"]
DASH = "—"


def _sig3(v: float) -> str:
    if v == 0:
        return "0"
    exp = math.floor(math.log10(abs(v)))
    decimals = 2 - exp
    r = round(v, decimals)
    if r != 0 and math.floor(math.log10(abs(r))) != exp:  # rounding carried, e.g. 0.9995 -> 1.00
        decimals -= 1
        r = round(v, decimals)
    return f"{r:.{max(decimals, 0)}f}"


def _pct(v: float) -> str:
    pct = v * 100.0
    if 0 < abs(pct) < 0.1:
        return f"{pct:.1g}"
    return f"{pct:.1f}"


def format_rate(v: float, mode: Mode) -> str:
    if v is None or math.isnan(v):
        return DASH
    return f"{_pct(v)}%" if mode == "guided" else _sig3(v)


def format_ci(low: float, high: float, mode: Mode) -> str:
    def one(v: float) -> str:
        if v is None or math.isnan(v):
            return DASH
        return _pct(v) if mode == "guided" else _sig3(v)

    return f"[{one(low)}, {one(high)}]"


def format_count(n: int | float) -> str:
    if isinstance(n, float) and math.isnan(n):
        return DASH
    return f"{int(n):,}"


def format_threshold(t: float, low: float = math.nan, high: float = math.nan) -> str:
    """Shortest rounding of ``t`` within 5% of the gap to its neighbours ``low``/``high``."""
    if t is None or math.isnan(t):
        return DASH
    t = float(t) + 0.0  # plain float; turns -0.0 into 0.0
    if math.isinf(t):
        return "∞" if t > 0 else "−∞"
    gaps = [abs(t - b) for b in (low, high) if b is not None and math.isfinite(b)]
    tol = 0.05 * min(gaps) * 2 if gaps else abs(t) * 1e-6
    for sig in range(1, 18):
        s = f"{t:.{sig}g}"
        v = float(s)
        if abs(v - t) <= tol and (math.isnan(low) or v > low) and (math.isnan(high) or v < high):
            return s
    return repr(float(t))


def operating_point_sentence(tpr: float, fpr: float) -> str:
    """Plain sentence in event terms (spec §5.4), per 1,000 false and 100 true events."""
    alarms = round(fpr * 1000)
    caught = round(tpr * 100)
    alarm_verb = "is" if alarms == 1 else "are"
    caught_verb = "is" if caught == 1 else "are"
    return (
        f"At this threshold, out of 1,000 false events, {alarms:,} {alarm_verb} flagged as "
        f"true; out of 100 true events, {caught} {caught_verb} caught."
    )


def format_sig3(v: float) -> str:
    """Three significant digits, fixed notation (``48.7``, ``0.0123``, ``1230``)."""
    v = float(v) + 0.0
    if math.isinf(v):
        return "∞" if v > 0 else "−∞"
    return _sig3(v)
