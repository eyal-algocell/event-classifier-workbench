"""M12-T06: no code path references an update, telemetry or other remote URL (REQ-3-12,
REQ-15-10).

Every text file that ships in the wheel (the ``ecw`` package, including the built web
app when present) is scanned for ``http(s)://`` addresses. The only ones allowed are
identifiers that are never fetched (XML namespaces, a JSON-Schema id, React's error
decoder link inside an error string), loopback addresses, and the test-mode CSP probe.
"""

from __future__ import annotations

import os
import re
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "ecw"
TEXT = {
    ".py", ".js", ".mjs", ".cjs", ".html", ".css", ".svg", ".webmanifest", ".yaml", ".yml",
    ".json", ".j2", ".txt", ".md",
}  # fmt: skip
URL = re.compile(r"(?:https?|wss?)://[A-Za-z0-9.\-]+(?::\d+)?[^\s\"'`<>)]*")
# protocol-relative addresses inside a quoted string or url(...): "//cdn.example.com/x"
PROTOCOL_RELATIVE = re.compile(
    r"(?<=[\"'`(])//[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+\.[A-Za-z]{2,}[^\s\"'`<>)]*"
)

ALLOWED = (
    re.compile(
        r"^http://www\.w3\.org/(2000/svg|1999/xhtml|1999/xlink|XML/1998/namespace|1998/Math/MathML)$"
    ),
    re.compile(r"^https://json-schema\.org/draft/2020-12/schema$"),
    re.compile(r"^https://reactjs\.org/docs/error-decoder\.html\?invariant=$"),
    re.compile(r"^http://(127\.0\.0\.1|localhost)(:\d+)?[./]?$"),
)
# the deliberate probe of the CSP test (served only in test mode)
PROBE = ("ecw/api/testing.py", "http://example.com/x.png")


def _allowed(path: str, url: str) -> bool:
    if path.endswith("LICENSE.txt"):  # licence texts (the bundled font's OFL): not code
        return True
    return any(a.match(url) for a in ALLOWED) or (path, url) == PROBE


def _scan(files: dict[str, str]) -> list[tuple[str, str]]:
    return [
        (p, u)
        for p, text in files.items()
        for u in URL.findall(text) + PROTOCOL_RELATIVE.findall(text)
        if not _allowed(p, u)
    ]


def test_package_sources_reference_no_remote_url() -> None:
    files = {
        p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8", errors="replace")
        for p in PACKAGE.rglob("*")
        # the synthetic datasets are numbers only (and large)
        if p.is_file()
        and p.suffix in TEXT
        and p.relative_to(PACKAGE).parts[:2] != ("synth", "data")
    }
    assert files
    found = _scan(files)
    assert not found, found[:10]


def test_built_wheel_references_no_remote_url() -> None:
    """When the clean-install job has built the wheel, scan exactly what ships."""
    wheel = os.environ.get("ECW_WHEEL")
    if not wheel:
        pytest.skip("no built wheel (run by nox -s clean_install)")
    with zipfile.ZipFile(wheel) as z:
        files = {
            n: z.read(n).decode("utf-8", errors="replace")
            for n in z.namelist()
            if Path(n).suffix in TEXT and not n.startswith("ecw/synth/data/")
        }
    found = _scan(files)
    assert not found, found[:10]


def test_the_scan_can_fail() -> None:
    found = _scan({"ecw/x.py": "fetch('https://updates.example.org/check?v=1')"})
    assert [u for _, u in found] == ["https://updates.example.org/check?v=1"]
    found = _scan(
        {
            "ecw/api/static/assets/a.js": 'new WebSocket("wss://t.example.net/live");'
            'fetch("//cdn.example.com/lib.js") // a comment, not an address',
            "ecw/api/static/icon.svg": '<image href="https://img.example.com/a.png"/>',
        }
    )
    assert sorted(u for _, u in found) == [
        "//cdn.example.com/lib.js",
        "https://img.example.com/a.png",
        "wss://t.example.net/live",
    ]
