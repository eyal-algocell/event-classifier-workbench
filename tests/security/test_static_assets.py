"""M0-T09: built frontend contains no external URLs; TypeScript strict (REQ-3-05, REQ-15-14)."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "ecw" / "api" / "static"

# Exact URL-like strings the bundle may contain. None is ever fetched: XML namespaces
# used by React DOM, and React's error-decoder link in production error messages.
# Exact match only: a prefix such as https://github.com/ would let an update check
# through. Extend this list deliberately, one exact string at a time.
ALLOWED_URLS = frozenset(
    {
        "http://www.w3.org/1998/Math/MathML",
        "http://www.w3.org/1999/xhtml",
        "http://www.w3.org/1999/xlink",
        "http://www.w3.org/2000/svg",
        "http://www.w3.org/XML/1998/namespace",
        "https://reactjs.org/docs/error-decoder.html?invariant=",
    }
)
URL_RE = re.compile(rb"(?:https?|wss?|ftp)://[A-Za-z0-9._~:/?#@!$&*+,;=%-]+")
# Protocol-relative references (//host/...) in CSS url() and HTML/JS attributes.
RELATIVE_RE = re.compile(rb"(?:url\(\s*[\x22\x27]?|(?:src|href|action)=[\x22\x27])//[A-Za-z0-9.-]+")


def external_urls(root: Path) -> list[str]:
    found: list[str] = []
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix in {".woff", ".woff2", ".png", ".ico"}:
            continue
        data = path.read_bytes()
        for m in URL_RE.finditer(data):
            url = m.group().decode("utf-8", "replace")
            if url not in ALLOWED_URLS:
                found.append(f"{path.relative_to(root)}: {url}")
        for m in RELATIVE_RE.finditer(data):
            found.append(f"{path.relative_to(root)}: {m.group().decode('utf-8', 'replace')}")
    return found


@pytest.fixture
def built_static() -> Path:
    if not (STATIC / "index.html").is_file():
        if os.environ.get("ECW_REQUIRE_STATIC") == "1":
            pytest.fail("frontend build missing: run `npm --prefix frontend run build`")
        pytest.skip("frontend not built (the `frontend` nox session runs this check after build)")
    return STATIC


def test_built_assets_have_no_external_urls(built_static: Path) -> None:
    assert external_urls(built_static) == []


def test_index_references_only_local_assets(built_static: Path) -> None:
    html = (built_static / "index.html").read_text(encoding="utf-8")
    refs = re.findall(r'(?:src|href)="([^"]+)"', html)
    assert refs, "index.html references no assets"
    assert all(r.startswith("/assets/") or r.startswith("./assets/") for r in refs), refs


def test_font_is_bundled(built_static: Path) -> None:
    assert list((built_static / "assets").glob("*.woff2")), "no bundled woff2 font"


@pytest.mark.parametrize(
    ("content", "hit"),
    [
        ('fetch("https://cdn.example.com/x.js")', "https://cdn.example.com/x.js"),
        ('new WebSocket("wss://telemetry.example.com/s")', "wss://telemetry.example.com/s"),
        ("@font-face{src:url(//rsms.me/inter/x.woff2)}", "url(//rsms.me"),
        ('<script src="//cdn.example.com/a.js">', 'src="//cdn.example.com'),
        ('fetch("https://github.com/org/ecw/releases/latest")', "https://github.com/org/ecw"),
        ('a="https://rsms.me/inter/inter.css"', "https://rsms.me/inter/inter.css"),
    ],
)
def test_detector_flags_external_references(tmp_path: Path, content: str, hit: str) -> None:
    (tmp_path / "a.js").write_text(content, encoding="utf-8")
    found = external_urls(tmp_path)
    assert len(found) == 1 and hit in found[0], found


def test_detector_allows_exact_namespaces(tmp_path: Path) -> None:
    (tmp_path / "b.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
    assert external_urls(tmp_path) == []


def _strip_jsonc(text: str) -> str:
    return re.sub(r"^\s*//.*$", "", text, flags=re.MULTILINE)


def test_tsconfig_strict() -> None:
    cfg = json.loads(_strip_jsonc((ROOT / "frontend" / "tsconfig.json").read_text("utf-8")))
    opts = cfg["compilerOptions"]
    assert opts["strict"] is True
    assert opts.get("noUncheckedIndexedAccess") is True
