"""Shared pytest configuration: Hypothesis profiles (spec §14.1)."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from hypothesis import HealthCheck, settings

from ecw import _netguard

pytest_plugins = ["pytester"]

# Every test runs with outbound network access blocked (spec §3, §14.1).
_netguard.install()

settings.register_profile("ci", max_examples=200, deadline=None)
settings.register_profile(
    "nightly",
    max_examples=5000,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "ci"))


@pytest.fixture(autouse=True)
def _fail_on_blocked_network_attempts(request: pytest.FixtureRequest) -> Iterator[None]:
    """A blocked attempt fails the test even if a library swallowed the exception."""
    before = len(_netguard.attempts())
    yield
    if request.node.get_closest_marker("netguard_probe") is not None:
        return
    new = _netguard.attempts()[before:]
    if new:
        pytest.fail(f"blocked outbound network attempt(s) during test: {new}", pytrace=False)
