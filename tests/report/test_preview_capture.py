"""The preview's screenshot survives Chromium's transient capture failure (M12 verification).

Headless Chromium now and then answers Page.captureScreenshot with "Unable to capture
screenshot" (seen in 1 of 3 runs of the report e2e tests). A preview should not fail for
that, so the capture is asked again; any other error, or a capture that keeps failing,
still surfaces.
"""

from __future__ import annotations

from typing import Any

import pytest
from playwright.sync_api import Error as PlaywrightError

from ecw.report.pdf import _capture

TRANSIENT = "Protocol error (Page.captureScreenshot): Unable to capture screenshot"
CLIP = {"x": 0, "y": 0, "width": 10, "height": 10}


class _Page:
    def __init__(self, errors: list[str]) -> None:
        self.errors = list(errors)
        self.calls = 0

    def screenshot(self, **kw: Any) -> bytes:
        self.calls += 1
        assert kw["clip"] == CLIP and kw["type"] == "png"
        if self.errors:
            raise PlaywrightError(self.errors.pop(0))
        return b"png"


def test_a_transient_capture_failure_is_retried() -> None:
    page = _Page([TRANSIENT, TRANSIENT])
    assert _capture(page, CLIP, wait=0) == b"png"  # type: ignore[arg-type]
    assert page.calls == 3


def test_a_capture_that_keeps_failing_surfaces() -> None:
    page = _Page([TRANSIENT] * 10)
    with pytest.raises(PlaywrightError, match="Unable to capture screenshot"):
        _capture(page, CLIP, wait=0)  # type: ignore[arg-type]
    assert page.calls == 3


def test_other_errors_are_not_retried() -> None:
    page = _Page(["Target page, context or browser has been closed"])
    with pytest.raises(PlaywrightError, match="closed"):
        _capture(page, CLIP, wait=0)  # type: ignore[arg-type]
    assert page.calls == 1
