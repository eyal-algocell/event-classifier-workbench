"""PDF rendering for the report (spec §3, §11.1; SPEC_NOTES N45).

`render_pdf` prints the report HTML through a `PdfRenderer`, then stamps a running
header (the section the page belongs to) and a footer (``Page k of n``) on every page.

The page -> section map comes from the PDF outline the renderer builds from the section
headings, so no hidden marker text ends up in the document's text layer. The stamp is a
second, transparent page set printed by the same renderer and merged with pypdf, so its
text stays selectable and vector.

The default renderer is Playwright's Chromium with networking hard-blocked: a host
resolver that resolves nothing, background networking and component updates off, an
offline context, and every request other than ``data:``/``about:`` aborted and recorded.
Its profile lives in a temporary folder inside the session folder and is removed after
each render. WeasyPrint is used instead when ``ECW_PDF_RENDERER=weasyprint`` and it is
installed (it needs GTK/Pango, which pip cannot install on Windows).
"""

from __future__ import annotations

import html
import io
import os
import shutil
import time
import uuid
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, cast

from pypdf import PdfReader, PdfWriter

from ecw.core.exceptions import EcwError

if TYPE_CHECKING:
    from playwright.sync_api import FloatRect, Page, PdfMargins

INSTALL_ACTION = (
    "Install the PDF renderer: run `python -m playwright install chromium` "
    "(or set ECW_PDF_RENDERER=weasyprint with WeasyPrint installed), then try again."
)
# content margins leave room for the stamped header and footer
MARGINS = {"top": "22mm", "bottom": "20mm", "left": "16mm", "right": "16mm"}
NO_MARGINS = {"top": "0", "bottom": "0", "left": "0", "right": "0"}


class PdfUnavailable(EcwError):
    code = "pdf_unavailable"
    action = INSTALL_ACTION
    status = 503

    @property
    def message(self) -> str:
        return str(self)


@dataclass(frozen=True)
class SectionMark:
    """A report section: its key, and the heading text that opens it in the document."""

    key: str
    title: str


Print = Callable[[str, dict[str, str]], bytes]


class PdfRenderer(Protocol):
    """Prints HTML to PDF; ``open`` yields a print function valid for one report."""

    def open(self, workdir: Path) -> Any: ...


@dataclass
class ChromiumRenderer:
    executable: Path | None = None
    blocked: list[str] = field(default_factory=list)
    last_profile: Path | None = None

    @staticmethod
    def launch_args() -> list[str]:
        return [
            "--host-resolver-rules=MAP * ~NOTFOUND",
            "--disable-background-networking",
            "--disable-component-update",
            "--disable-sync",
            "--disable-default-apps",
            "--disable-domain-reliability",
            "--no-first-run",
            "--no-pings",
            "--metrics-recording-only",
        ]

    @contextmanager
    def open(self, workdir: Path) -> Iterator[Print]:
        with self.page(workdir) as page:

            def print_pdf(doc: str, margins: dict[str, str]) -> bytes:
                page.set_content(doc, wait_until="load")
                out: bytes = page.pdf(
                    format="A4",
                    print_background=True,
                    margin=cast("PdfMargins", margins),
                    prefer_css_page_size=False,
                    outline=True,
                    tagged=True,
                )
                return out

            yield print_pdf

    @contextmanager
    def page(self, workdir: Path) -> Iterator[Page]:
        """An offline Chromium page; its profile lives in ``workdir`` and is removed."""
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import Route, sync_playwright

        profile = workdir / f".pdf-profile-{uuid.uuid4().hex[:8]}"
        self.last_profile = profile

        def guard(route: Route) -> None:
            url = route.request.url
            if url.startswith(("data:", "about:")):
                route.continue_()
            else:
                self.blocked.append(url)
                route.abort()

        try:
            with sync_playwright() as p:
                try:
                    ctx = p.chromium.launch_persistent_context(
                        str(profile),
                        headless=True,
                        args=self.launch_args(),
                        executable_path=str(self.executable) if self.executable else None,
                        offline=True,
                        service_workers="block",
                    )
                except PlaywrightError as e:
                    raise PdfUnavailable(f"The PDF renderer could not start: {e.message}") from e
                try:
                    ctx.route("**/*", guard)
                    yield ctx.new_page()
                finally:
                    ctx.close()
        finally:
            _remove(profile)


@dataclass
class WeasyPrintRenderer:
    blocked: list[str] = field(default_factory=list)

    @contextmanager
    def open(self, workdir: Path) -> Iterator[Print]:
        import weasyprint

        def fetch(url: str) -> dict[str, Any]:
            if url.startswith("data:"):
                return dict(weasyprint.default_url_fetcher(url))
            self.blocked.append(url)
            raise ValueError(f"blocked: {url}")

        def print_pdf(doc: str, margins: dict[str, str]) -> bytes:
            page_css = (
                "@page { size: A4; margin: "
                f"{margins['top']} {margins['right']} {margins['bottom']} {margins['left']}; }}"
            )
            out: bytes = weasyprint.HTML(string=doc, url_fetcher=fetch).write_pdf(
                stylesheets=[weasyprint.CSS(string=page_css)]
            )
            return out

        yield print_pdf


def select_renderer() -> PdfRenderer:
    """Chromium by default; WeasyPrint when configured (and then it must be installed)."""
    if os.environ.get("ECW_PDF_RENDERER", "").strip().lower() == "weasyprint":
        try:
            import weasyprint  # noqa: F401
        except ImportError as e:
            raise PdfUnavailable(
                "ECW_PDF_RENDERER is set to WeasyPrint, but WeasyPrint is not installed."
            ) from e
        return WeasyPrintRenderer()
    return ChromiumRenderer()


def render_pdf(
    doc: str,
    sections: Sequence[SectionMark],
    *,
    workdir: Path,
    renderer: PdfRenderer | None = None,
) -> bytes:
    """Print ``doc`` as A4 and stamp each page with its section title and page number."""
    renderer = renderer or select_renderer()
    with renderer.open(workdir) as print_pdf:
        raw = print_pdf(doc, MARGINS)
        titles = page_sections(PdfReader(io.BytesIO(raw)), sections)
        stamp = PdfReader(io.BytesIO(print_pdf(_stamp_html(titles), NO_MARGINS)))
    # cloning keeps the outline (the PDF's bookmarks) along with the pages
    writer = PdfWriter(clone_from=io.BytesIO(raw))
    if len(stamp.pages) != len(writer.pages):
        raise RuntimeError(f"stamp has {len(stamp.pages)} pages for {len(writer.pages)}")
    for page, overlay in zip(writer.pages, stamp.pages, strict=True):
        page.merge_page(overlay)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def page_sections(reader: PdfReader, sections: Sequence[SectionMark]) -> list[str]:
    """The section title each page belongs to, from the outline's heading destinations."""
    starts: dict[str, int] = {}
    wanted = {s.title for s in sections}

    def walk(items: list[Any]) -> None:
        for item in items:
            if isinstance(item, list):
                walk(item)
                continue
            title = str(item.title).strip()
            page = reader.get_destination_page_number(item)
            if title in wanted and title not in starts and page is not None:
                starts[title] = page

    walk(reader.outline)
    missing = [s.title for s in sections if s.title not in starts]
    if missing:
        raise ValueError(f"section headings not found in the PDF outline: {missing}")
    order = sorted(((starts[s.title], i, s.title) for i, s in enumerate(sections)))
    out: list[str] = []
    for k in range(len(reader.pages)):
        current = order[0][2]
        for start, _, title in order:
            if start <= k:
                current = title
        out.append(current)
    return out


def _stamp_html(titles: Sequence[str]) -> str:
    n = len(titles)
    pages = "".join(
        '<div class="p">'
        f'<div class="h">{html.escape(t)}</div>'
        f'<div class="f">Page {k} of {n}</div>'
        "</div>"
        for k, t in enumerate(titles, start=1)
    )
    return (
        "<!doctype html><html><head><meta charset='utf-8'><style>"
        f"{_font_face()}"
        "@page{size:A4;margin:0}html,body{margin:0;background:transparent}"
        "body{font-family:'Inter Variable',sans-serif;font-size:8.5pt;color:#4d5563}"
        ".p{position:relative;width:210mm;height:297mm;break-after:page;overflow:hidden}"
        ".p:last-child{break-after:auto}"
        ".h{position:absolute;top:9mm;left:16mm;right:16mm;border-bottom:0.3pt solid #c9ced8;"
        "padding-bottom:1.5mm}"
        ".f{position:absolute;bottom:8mm;right:16mm}"
        f"</style></head><body>{pages}</body></html>"
    )


def _font_face() -> str:
    """The report's font, so the stamped header and footer match the body."""
    from ecw.report.html import font_uri

    return (
        "@font-face{font-family:'Inter Variable';font-weight:100 900;"
        f"src:url({font_uri()}) format('woff2')}}"
    )


def _remove(path: Path) -> None:
    """Remove the renderer profile; Chromium may hold files for a moment after closing."""
    for _ in range(50):
        if not path.exists():
            return
        try:
            shutil.rmtree(path)
            return
        except OSError:
            time.sleep(0.1)
    shutil.rmtree(path)


def render_report_pdf(data: Any, *, workdir: Path, renderer: PdfRenderer | None = None) -> bytes:
    """The report as an A4 PDF: the same HTML as the HTML report, with the print styles,
    stamped with each page's section title and number."""
    from ecw.report.data import SECTION_TITLES
    from ecw.report.html import render_html

    css = (Path(__file__).parent / "templates" / "print.css").read_text(encoding="utf-8")
    doc = render_html(data, extra_css=css)
    marks = [SectionMark(k, SECTION_TITLES[k]) for k in data.included()]
    return render_pdf(doc, marks, workdir=workdir, renderer=renderer)


PREVIEW_WIDTH = 900
PREVIEW_SLICE = 1400


def render_preview(
    doc: str, *, workdir: Path, renderer: ChromiumRenderer | None = None
) -> list[bytes]:
    """The HTML report as PNG slices, for the Report screen's preview: the app's CSP does
    not allow framing a document with inline styles, so the screen shows images of
    exactly the file that Export HTML writes."""
    r = renderer or ChromiumRenderer()
    with r.page(workdir) as page:
        page.set_viewport_size({"width": PREVIEW_WIDTH, "height": PREVIEW_SLICE})
        page.set_content(doc, wait_until="load")
        height = int(page.evaluate("document.documentElement.scrollHeight"))
        slices = []
        for top in range(0, height, PREVIEW_SLICE):
            clip = {
                "x": 0,
                "y": top,
                "width": PREVIEW_WIDTH,
                "height": min(PREVIEW_SLICE, height - top),
            }
            slices.append(page.screenshot(clip=cast("FloatRect", clip), full_page=True, type="png"))
        return slices
