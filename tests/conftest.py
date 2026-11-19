"""Shared pytest configuration: Hypothesis profiles (spec §14.1)."""

from __future__ import annotations

import os

from hypothesis import HealthCheck, settings

from ecw import _netguard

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
