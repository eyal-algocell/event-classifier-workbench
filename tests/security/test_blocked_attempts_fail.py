"""Review fix: a blocked network attempt fails the test that made it (REQ-3-12, REQ-14.1-09).

OutboundBlocked subclasses ConnectionRefusedError, so a library may catch it and carry
on. The autouse fixture in tests/conftest.py turns any recorded attempt into a failure.
"""

from __future__ import annotations

from pathlib import Path

import pytest

# The inner runs share this process, so their deliberate attempts are recorded here too.
pytestmark = [pytest.mark.security, pytest.mark.netguard_probe]

CONFTEST = Path(__file__).resolve().parents[1] / "conftest.py"


def test_swallowed_attempt_fails_the_test(pytester: pytest.Pytester) -> None:
    pytester.makeconftest(CONFTEST.read_text(encoding="utf-8"))
    pytester.makepyfile(
        """
        import socket

        def test_quiet_update_check():
            try:
                socket.getaddrinfo("updates.invalid", 443)
            except ConnectionError:
                pass  # a library that fails quietly
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:cacheprovider")
    result.assert_outcomes(errors=1, passed=1)
    result.stdout.fnmatch_lines(["*blocked outbound network attempt*updates.invalid*"])


def test_marked_probe_may_trigger_the_guard(pytester: pytest.Pytester) -> None:
    pytester.makeconftest(CONFTEST.read_text(encoding="utf-8"))
    pytester.makeini(
        "[pytest]\nmarkers =\n    netguard_probe: deliberately triggers the network guard\n"
    )
    pytester.makepyfile(
        """
        import socket
        import pytest

        @pytest.mark.netguard_probe
        def test_probe():
            with pytest.raises(ConnectionError):
                socket.getaddrinfo("probe.invalid", 443)
        """
    )
    pytester.runpytest_inprocess("-p", "no:cacheprovider").assert_outcomes(passed=1)
