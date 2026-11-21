"""Request helpers shared by routes: the workspace, the active session, part rows."""

from __future__ import annotations

from typing import Any

import numpy as np
from fastapi import Request
from numpy.typing import NDArray

from ecw.api.errors import ApiError
from ecw.api.workspace import Active, Workspace
from ecw.core.dataset import Dataset
from ecw.core.profile import DATA_PART_LABEL


def workspace(request: Request) -> Workspace:
    ws: Workspace = request.app.state.workspace
    return ws


def active(request: Request) -> Active:
    return workspace(request).require()


class TestPartLocked(ApiError):
    __test__ = False

    def __init__(self) -> None:
        super().__init__(
            423,
            "test_locked",
            "Test results are shown only through 'Evaluate on test'.",
            "Use 'Evaluate on test' on the Models screen when the configuration is final.",
        )


def feature_index(ds: Dataset, name: str) -> int:
    if name not in ds.features:
        raise ApiError(
            404,
            "unknown_feature",
            f"There is no feature {name!r}.",
            f"Choose one of: {', '.join(ds.features)}.",
        )
    return ds.features.index(name)


def part_rows(a: Active, ds: Dataset, part: str | None) -> tuple[NDArray[np.bool_], str]:
    """Row mask and label for a part. Without a confirmed split every screen uses all
    data; Test-part rows are never available here (spec §7.4)."""
    key = (part or "default").strip().lower()
    if key == "test":
        raise TestPartLocked()
    split = a.split_result(ds) if hasattr(a, "split_result") else None
    if split is None:
        if key not in ("default", "all", "train"):
            raise ApiError(
                409,
                "no_split",
                f"There is no {key} part: no split is confirmed yet.",
                "Confirm a split on the Split screen first.",
            )
        return np.ones(len(ds.y), dtype=bool), "all data"
    if key in ("default", "train"):
        return split.mask(0), "Train"
    if key == "validation":
        return split.mask(1), "Validation"
    if key == "all":
        return np.ones(len(ds.y), dtype=bool), "all data"
    raise ApiError(422, "unknown_part", f"Unknown part {part!r}.", "Use train, validation or all.")


def descriptive(payload: dict[str, Any]) -> dict[str, Any]:
    return {**payload, "data_part": DATA_PART_LABEL}
