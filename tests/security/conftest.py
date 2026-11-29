"""The end-to-end security tests use the E2E server and browser (tests/e2e)."""

from tests.e2e.conftest import (  # noqa: F401
    browser,
    frontend_build,
    playwright_instance,
)
