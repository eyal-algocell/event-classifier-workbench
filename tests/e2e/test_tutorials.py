"""M11-T05..T12: every shipped tutorial runs end to end in both modes (REQ-13.1-05,
REQ-14.6-01). The fixture tutorial (tests/fixtures/tutorials/fx.yaml) proves the runner."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page

from ecw.tutorials.loader import load_all
from tests.e2e.conftest import Server
from tests.e2e.tutorial_runner import run_tutorial

MODES = ("show_me", "let_me")
SHIPPED = sorted(load_all(), key=lambda t: (len(t), t))


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("tid", SHIPPED)
def test_tutorial(app: Page, server: Server, tid: str, mode: str) -> None:
    run_tutorial(app, server, tid, mode)


@pytest.mark.parametrize("mode", MODES)
def test_fixture_tutorial(app: Page, server: Server, mode: str) -> None:
    run_tutorial(app, server, "FX", mode)
