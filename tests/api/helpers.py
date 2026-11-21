"""Shared helpers for API tests: load data through the API and rebuild it in core."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

import numpy as np
from fastapi.testclient import TestClient

from ecw.api.jsonable import jsonable
from ecw.core.dataset import Dataset, HandlingChoices, prepare
from ecw.core.io import read_table
from ecw.core.mapping import infer_mapping
from ecw.core.validate import detect_sentinels, excluded_from_ranking, validate

D02 = Path(__file__).parents[2] / "ecw" / "synth" / "data" / "D02.csv"


def load_synthetic(client: TestClient, dataset_id: str = "D02") -> dict[str, Any]:
    r = client.post("/api/dataset/synthetic", json={"id": dataset_id})
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    return body


def core_dataset(home: Path, session_id: str) -> tuple[Dataset, set[str]]:
    """The dataset rebuilt directly from the stored upload with core functions only."""
    folder = home / "sessions" / session_id / "input"
    path = next(folder.iterdir())
    t = read_table(path)
    m = infer_mapping(t)
    ds = prepare(t, m, HandlingChoices(), detect_sentinels(t, m))
    return ds, excluded_from_ranking(validate(t, m))


def same(api: Any, core: Any) -> bool:
    return bool(json.loads(json.dumps(api)) == json.loads(json.dumps(jsonable(core))))


def unpack(v: Any) -> list[Any]:
    """Decode a packed array ({dtype, b64}) or pass a plain list through."""
    if isinstance(v, dict) and "b64" in v:
        arr = np.frombuffer(
            base64.b64decode(v["b64"]), dtype=np.dtype(v["dtype"]).newbyteorder("<")
        )
        return [x for x in arr.tolist()]
    special = {"inf": float("inf"), "-inf": float("-inf"), None: float("nan")}
    return [special[x] if x is None or isinstance(x, str) else x for x in v]
