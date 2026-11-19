"""M0-T09: built frontend contains no external URLs; TypeScript strict (REQ-3-05, REQ-15-14)."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "ecw" / "api" / "static"

# Strings that look like URLs but are never fetched: XML namespaces, spec and
# license references inside comments of bundled libraries.
ALLOWED_PREFIXES = (
    "http://www.w3.org/",
    "https://www.w3.org/",
    "https://reactjs.org/docs/error-decoder.html",
    "https://react.dev/errors/",
    "https://github.com/",
    "https://fb.me/",
    "https://developer.mozilla.org/",
    "https://html.spec.whatwg.org/",
    "https://tc39.es/",
    "https://openfontlicense.org",
    "http://scripts.sil.org/OFL",
    "https://scripts.sil.org/OFL",
    "https://rsms.me/",
)
URL_RE = re.compile(rb"https?://[^\s\x22\x27\x60()<>\x5c]+")  # stop at space " ' ` ( ) < > \


def external_urls(root: Path) -> list[str]:
    found: list[str] = []
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix in {".woff", ".woff2", ".png", ".ico"}:
            continue
        for m in URL_RE.finditer(path.read_bytes()):
            url = m.group().decode("utf-8", "replace")
            if not url.startswith(ALLOWED_PREFIXES):
                found.append(f"{path.relative_to(root)}: {url}")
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


def test_detector_flags_an_external_url(tmp_path: Path) -> None:
    (tmp_path / "a.js").write_text('fetch("https://cdn.example.com/x.js")', encoding="utf-8")
    (tmp_path / "b.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
    assert external_urls(tmp_path) == ["a.js: https://cdn.example.com/x.js"]


def _strip_jsonc(text: str) -> str:
    return re.sub(r"^\s*//.*$", "", text, flags=re.MULTILINE)


def test_tsconfig_strict() -> None:
    cfg = json.loads(_strip_jsonc((ROOT / "frontend" / "tsconfig.json").read_text("utf-8")))
    opts = cfg["compilerOptions"]
    assert opts["strict"] is True
    assert opts.get("noUncheckedIndexedAccess") is True
