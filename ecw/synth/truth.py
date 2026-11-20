"""Read and write ``<id>.truth.json`` sidecars (spec §12.1).

Files are strict JSON: no NaN or Infinity literals. NumPy scalars and arrays are
converted to plain numbers and lists. Keys keep their insertion order and the output
is stable, so a regenerated file is byte-identical.
"""

from __future__ import annotations

import json
import math
from importlib import resources
from pathlib import Path
from typing import Any

import numpy as np

TRUTH_SCHEMA: dict[str, Any] = json.loads(
    resources.files("ecw.synth").joinpath("truth.schema.json").read_text(encoding="utf-8")
)


def _plain(value: Any, path: str = "$") -> Any:
    if isinstance(value, dict):
        return {str(k): _plain(v, f"{path}.{k}") for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_plain(v, f"{path}[{i}]") for i, v in enumerate(value)]
    if isinstance(value, np.ndarray):
        return _plain(value.tolist(), path)
    if isinstance(value, np.bool_ | bool):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, float | np.floating):
        f = float(value)
        if not math.isfinite(f):
            raise ValueError(f"non-finite number at {path}: {f}")
        return f
    return value


def dumps_truth(truth: dict[str, Any]) -> str:
    return json.dumps(_plain(truth), indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def loads_truth(text: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(text)
    return data


def write_truth(path: Path, truth: dict[str, Any]) -> None:
    path.write_text(dumps_truth(truth), encoding="utf-8", newline="\n")


def read_truth(path: Path) -> dict[str, Any]:
    return loads_truth(path.read_text(encoding="utf-8"))
