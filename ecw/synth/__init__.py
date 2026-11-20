"""Synthetic datasets with independent ground truth (spec §12). Must not import ecw.core."""

# Importing the generator modules registers their datasets.
from ecw.synth import adas as _adas  # noqa: F401
from ecw.synth import combine as _combine  # noqa: F401
from ecw.synth import dirty as _dirty  # noqa: F401
from ecw.synth import gaussian as _gaussian  # noqa: F401
from ecw.synth import rules as _rules  # noqa: F401
from ecw.synth import shapes as _shapes  # noqa: F401
from ecw.synth.registry import (
    DEFAULT_SEED,
    NotInThisVersion,
    SynthDataset,
    generate,
    registered_ids,
)

__all__ = ["DEFAULT_SEED", "NotInThisVersion", "SynthDataset", "generate", "registered_ids"]
