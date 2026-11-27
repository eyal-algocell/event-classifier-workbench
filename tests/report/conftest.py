"""Report tests run against the same app fixtures as the API tests."""

from __future__ import annotations

import pytest

from tests.api.conftest import client, home

__all__ = ["client", "home"]


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--snapshot-update",
        action="store_true",
        default=False,
        help="rewrite the report layout snapshot (note the run in docs/PROGRESS.md)",
    )
