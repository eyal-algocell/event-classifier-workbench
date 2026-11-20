"""Synthetic datasets with independent ground truth (spec §12). Must not import ecw.core."""

from ecw.synth import gaussian as _gaussian  # noqa: F401  (registers D01–D03)
from ecw.synth.registry import (
    DEFAULT_SEED,
    NotInThisVersion,
    SynthDataset,
    generate,
    registered_ids,
)

__all__ = ["DEFAULT_SEED", "NotInThisVersion", "SynthDataset", "generate", "registered_ids"]
