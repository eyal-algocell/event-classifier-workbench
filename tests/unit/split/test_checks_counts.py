"""M5-T06: minimum class counts and prevalence drift (REQ-7.3-01, 02)."""

from __future__ import annotations

import numpy as np

from ecw.core.split_checks import min_class_counts, prevalence_drift


def assignment_with(part_pos: list[int], part_neg: list[int]) -> tuple[np.ndarray, np.ndarray]:
    a, y = [], []
    for part, (p, n) in enumerate(zip(part_pos, part_neg, strict=True)):
        a += [part] * (p + n)
        y += [1] * p + [0] * n
    return np.array(a, dtype=np.int8), np.array(y, dtype=np.int8)


def test_min_class_counts() -> None:
    cases = {29: "warn", 30: "pass", 4: "error", 5: "warn"}
    for n_pos, status in cases.items():
        a, y = assignment_with([200, 100, n_pos], [300, 100, 100])
        r = min_class_counts(a, y)
        assert r.status == status, n_pos
        assert r.key == "min_class_counts"
        assert r.blocks_fit is (status == "error")


def test_prevalence_drift() -> None:
    # overall 0.20; Test part at 0.27 (35% relative) warns, 0.26 (30%) passes
    a, y = assignment_with([530, 200, 270], [2470, 800, 730])  # overall exactly 0.20
    a2, y2 = assignment_with([540, 200, 260], [2460, 800, 740])
    assert prevalence_drift(a, y).status == "warn"
    assert prevalence_drift(a2, y2).status == "pass"
