"""M10-T01: PDF renderer and its interface (REQ-3-06, REQ-11.1-02 mechanics).

The fixture is a three-section HTML document with a vector chart, plus two references
that would reach the network if the renderer let them (an image and a stylesheet).
Expected page geometry is the A4 definition (210 x 297 mm = 595.28 x 841.89 pt).
"""

from __future__ import annotations

import io
import os
import sys
import types
from collections.abc import Iterator
from pathlib import Path

import pytest
from pypdf import PdfReader

from ecw import _netguard
from ecw.report.pdf import (
    ChromiumRenderer,
    PdfUnavailable,
    SectionMark,
    WeasyPrintRenderer,
    render_pdf,
    select_renderer,
    shutdown_renderers,
)

A4 = (595.28, 841.89)
SECTIONS = [
    SectionMark("summary", "1. Summary"),
    SectionMark("data", "2. Data"),
    SectionMark("screening", "3. Feature screening"),
]
FILLER = "<p>" + "Lorem ipsum dolor sit amet, consectetur adipiscing elit. " * 40 + "</p>"
CHART = (
    '<svg width="300" height="300" viewBox="0 0 300 300" xmlns="http://www.w3.org/2000/svg">'
    '<rect x="0" y="0" width="300" height="300" fill="none" stroke="#333"/>'
    '<path d="M0 300 L60 120 L300 0" fill="none" stroke="#0b6bb0" stroke-width="2"/>'
    "</svg>"
)


def _fixture() -> str:
    body = []
    for i, s in enumerate(SECTIONS):
        filler = FILLER * (6 if i == 1 else 1)  # section 2 spans several pages
        body.append(
            f'<section class="report-section" data-section="{s.key}"><h2>{s.title}</h2>'
            f"{filler}{CHART}</section>"
        )
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<link rel='stylesheet' href='https://cdn.example.invalid/x.css'>"
        "<style>.report-section+.report-section{break-before:page}"
        "body{font-family:sans-serif}</style></head><body>"
        "<img src='http://tracker.example.invalid/pixel.png' alt=''>"
        + "".join(body)
        + "</body></html>"
    )


@pytest.fixture(scope="module")
def rendered(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[tuple[bytes, ChromiumRenderer, Path]]:
    home = tmp_path_factory.mktemp("ecw_home")
    old = os.environ.get("ECW_HOME")
    os.environ["ECW_HOME"] = str(home)
    try:
        workdir = tmp_path_factory.mktemp("session")
        renderer = ChromiumRenderer()
        before = len(_netguard.attempts())
        pdf = render_pdf(_fixture(), SECTIONS, workdir=workdir, renderer=renderer)
        assert _netguard.attempts()[before:] == []  # this process tried nothing either
        yield pdf, renderer, workdir
    finally:
        shutdown_renderers()
        if old is None:
            os.environ.pop("ECW_HOME", None)
        else:
            os.environ["ECW_HOME"] = old


def test_pages_are_a4(rendered: tuple[bytes, ChromiumRenderer, Path]) -> None:
    reader = PdfReader(io.BytesIO(rendered[0]))
    assert len(reader.pages) >= 4  # section 2 runs over more than one page
    for page in reader.pages:
        w, h = float(page.mediabox.width), float(page.mediabox.height)
        assert abs(w - A4[0]) <= 1 and abs(h - A4[1]) <= 1, (w, h)


def test_every_page_has_its_number_and_section_title(
    rendered: tuple[bytes, ChromiumRenderer, Path],
) -> None:
    reader = PdfReader(io.BytesIO(rendered[0]))
    n = len(reader.pages)
    seen: list[str] = []
    for k, page in enumerate(reader.pages, start=1):
        text = page.extract_text()
        assert f"Page {k} of {n}" in text, (k, text[:200])
        titles = [s.title for s in SECTIONS if s.title in text]
        assert titles, (k, text[:200])
        seen.append(titles[0])
    # sections start in order and every page of a section carries that section's title
    assert seen[0] == "1. Summary" and seen[-1] == "3. Feature screening"
    assert seen.count("2. Data") >= 2
    order = [s.title for s in SECTIONS]
    assert [order.index(t) for t in seen] == sorted(order.index(t) for t in seen)


def test_text_is_selectable_and_charts_are_vector(
    rendered: tuple[bytes, ChromiumRenderer, Path],
) -> None:
    reader = PdfReader(io.BytesIO(rendered[0]))
    assert "Lorem ipsum" in reader.pages[0].extract_text()
    for page in reader.pages:
        resources = page.get("/Resources") or {}
        xobjects = resources.get("/XObject") or {}
        for name in xobjects:
            assert xobjects[name].get_object().get("/Subtype") != "/Image", name


def test_renderer_makes_no_outbound_connection(
    rendered: tuple[bytes, ChromiumRenderer, Path],
) -> None:
    blocked = rendered[1].blocked
    assert any("cdn.example.invalid" in u for u in blocked), blocked
    assert any("tracker.example.invalid" in u for u in blocked), blocked
    assert all(not (u.startswith("data:") or u.startswith("about:")) for u in blocked)
    args = rendered[1].launch_args()
    assert "--host-resolver-rules=MAP * ~NOTFOUND" in args
    assert "--disable-background-networking" in args
    assert "--disable-component-update" in args


def test_nothing_stays_on_disk(rendered: tuple[bytes, ChromiumRenderer, Path]) -> None:
    """User ruling (M10-T11): one browser per process, a fresh in-memory context per
    report. The report leaves nothing in the session folder; the browser's own temp
    folder is inside ECW_HOME and is removed when the renderers shut down."""
    renderer, workdir = rendered[1], rendered[2]
    assert list(workdir.iterdir()) == []
    root = renderer.browser_root
    assert root is not None and root.parent == Path(os.environ["ECW_HOME"])
    assert root.exists()
    shutdown_renderers()
    assert not root.exists()


def test_no_renderer_means_pdf_unavailable_with_the_install_action(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home, workdir = tmp_path / "home", tmp_path / "session"
    home.mkdir()
    workdir.mkdir()
    monkeypatch.setenv("ECW_HOME", str(home))
    broken = ChromiumRenderer(executable=tmp_path / "no-chromium.exe")
    with pytest.raises(PdfUnavailable) as err:
        render_pdf(_fixture(), SECTIONS, workdir=workdir, renderer=broken)
    assert err.value.code == "pdf_unavailable"
    assert "playwright install chromium" in err.value.action
    assert list(workdir.iterdir()) == [] and list(home.iterdir()) == []


def test_select_renderer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ECW_PDF_RENDERER", raising=False)
    assert isinstance(select_renderer(), ChromiumRenderer)
    # WeasyPrint only when configured and installed (an import stand-in for "installed")
    monkeypatch.setenv("ECW_PDF_RENDERER", "weasyprint")
    monkeypatch.setitem(sys.modules, "weasyprint", None)  # configured, not installed
    with pytest.raises(PdfUnavailable) as err:
        select_renderer()
    assert "WeasyPrint" in err.value.message
    monkeypatch.setitem(sys.modules, "weasyprint", types.ModuleType("weasyprint"))
    assert isinstance(select_renderer(), WeasyPrintRenderer)
