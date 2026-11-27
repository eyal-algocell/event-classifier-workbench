"""Report tests run against the same app fixtures as the API tests."""

from __future__ import annotations

from tests.api.conftest import client, home

__all__ = ["client", "home"]
