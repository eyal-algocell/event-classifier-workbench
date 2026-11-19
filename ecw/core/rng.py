"""Seed derivation (spec §7.1, §9.1, §15 determinism).

Every random operation in ECW draws from ``rng_for(session_seed, *purpose_keys)``.
Keys name the purpose ("split", "bootstrap", a feature name, a split version), so
streams are independent of each other and of the order in which they are created,
and there is no global RNG state anywhere.
"""

from __future__ import annotations

import hashlib

import numpy as np


def _key_words(key: str) -> list[int]:
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    return [int.from_bytes(digest[i : i + 4], "little") for i in range(0, 16, 4)]


def _entropy(seed: int, keys: tuple[str, ...]) -> list[int]:
    if seed < 0:
        raise ValueError(f"seed must be non-negative, got {seed}")
    words = [seed & 0xFFFFFFFF, (seed >> 32) & 0xFFFFFFFF, len(keys)]
    for key in keys:
        words.extend(_key_words(key))
    return words


def child_seed(seed: int, *keys: str) -> int:
    """A 64-bit seed derived from ``seed`` and an ordered tuple of purpose keys."""
    state = np.random.SeedSequence(_entropy(seed, keys)).generate_state(2, dtype=np.uint32)
    return int(state[0]) | (int(state[1]) << 32)


def rng_for(seed: int, *keys: str) -> np.random.Generator:
    """A PCG64 generator for one purpose, derived from the session seed."""
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(_entropy(seed, keys))))
