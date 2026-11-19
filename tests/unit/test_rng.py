"""M0-T06: seed derivation (REQ-15-11, REQ-9.1-08, REQ-7.1-07).

Every random operation draws from a generator derived from the session seed and a
purpose key, never from global RNG state.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import numpy as np

from ecw.core.rng import child_seed, rng_for

ROOT = Path(__file__).resolve().parents[2]


def test_child_seed_deterministic() -> None:
    assert child_seed(7, "split") == child_seed(7, "split")


def test_child_seed_stable_across_processes() -> None:
    code = "from ecw.core.rng import child_seed; print(child_seed(7, 'split', 'v1'))"
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    ).stdout.strip()
    assert int(out) == child_seed(7, "split", "v1")


def test_child_seed_differs_by_key() -> None:
    assert child_seed(7, "split") != child_seed(7, "bootstrap")


def test_child_seed_differs_by_parent() -> None:
    assert child_seed(7, "split") != child_seed(8, "split")


def test_key_order_matters() -> None:
    assert child_seed(7, "a", "b") != child_seed(7, "b", "a")


def test_keys_are_not_concatenated() -> None:
    # ("ab",) and ("a", "b") must be different streams.
    assert child_seed(7, "ab") != child_seed(7, "a", "b")


def test_child_seed_is_non_negative_64_bit() -> None:
    s = child_seed(20261120, "x")
    assert 0 <= s < 2**64


def test_rng_for_reproducible_and_independent() -> None:
    a = rng_for(7, "bootstrap").integers(0, 1_000_000, size=5)
    b = rng_for(7, "bootstrap").integers(0, 1_000_000, size=5)
    c = rng_for(7, "split").integers(0, 1_000_000, size=5)
    assert np.array_equal(a, b)
    assert not np.array_equal(a, c)


def test_rng_for_is_pcg64() -> None:
    assert isinstance(rng_for(1).bit_generator, np.random.PCG64)


def test_no_global_rng_use() -> None:
    pattern = re.compile(
        r"\b(np\.random\.seed|random\.seed|np\.random\.(rand|randn|randint|choice|shuffle|permutation)\()"
    )
    offenders = [
        str(p.relative_to(ROOT))
        for p in (ROOT / "ecw").rglob("*.py")
        if pattern.search(p.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def test_negative_seed_rejected() -> None:
    import pytest

    with pytest.raises(ValueError, match="non-negative"):
        child_seed(-1, "x")
