"""Perf fixtures: the API app on a temporary ECW_HOME (shared with tests/api), and the
E2E server and browser for the in-browser latency traces (shared with tests/e2e)."""

from tests.api.conftest import client, home  # noqa: F401
from tests.e2e.conftest import (  # noqa: F401
    app,
    browser,
    frontend_build,
    origins,
    page,
    playwright_instance,
    server,
)
