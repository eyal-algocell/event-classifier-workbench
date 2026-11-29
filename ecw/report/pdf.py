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
One browser serves the process (started on first use; starting Chromium per report took
10-20 s on the target machine); each report prints in a fresh in-memory context that is
closed afterwards, so nothing of a report stays on disk. The browser's own temporary
folder lives in ECW_HOME and is removed when the server stops (`shutdown_renderers`).
WeasyPrint is used instead when ``ECW_PDF_RENDERER=weasyprint`` and it is installed (it
needs GTK/Pango, which pip cannot install on Windows).
"""

from __future__ import annotations

import atexit
import html
import io
import os
import queue
import shutil
import threading
import time
import uuid
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeout
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, cast

from pypdf import PdfReader, PdfWriter

from ecw.core.exceptions import EcwError

if TYPE_CHECKING:
    from playwright.sync_api import Browser, FloatRect, Page, PdfMargins

INSTALL_ACTION = (
    "Install the PDF renderer: run `python -m playwright install chromium` "
    "(or set ECW_PDF_RENDERER=weasyprint with WeasyPrint installed), then try again."
)
# content margins leave room for the stamped header and footer
MARGINS = {"top": "22mm", "bottom": "20mm", "left": "16mm", "right": "16mm"}
NO_MARGINS = {"top": "0", "bottom": "0", "left": "0", "right": "0"}
CALL_TIMEOUT = 300.0  # seconds for one step in the browser (a long report prints in < 30 s)


class PdfUnavailable(EcwError):
    code = "pdf_unavailable"
    action = INSTALL_ACTION
    status = 503

    @property
    def message(self) -> str:
        return str(self)


class RendererStopped(PdfUnavailable):
    """The browser died or hung after a good start; the next report starts a new one."""

    action = "Export again; the PDF renderer restarts."


@dataclass(frozen=True)
class SectionMark:
    """A report section: its key, and the heading text that opens it in the document."""

    key: str
    title: str


Print = Callable[[str, dict[str, str]], bytes]


class PdfRenderer(Protocol):
    """Prints HTML to PDF; ``open`` yields a print function valid for one report."""

    def open(self, workdir: Path) -> Any: ...


class _Browser:
    """One headless Chromium, owned by one thread (Playwright's sync API is bound to the
    thread that starts it). Other threads hand it jobs with `call`. The browser's own
    temporary folder is created inside ``root`` (in ECW_HOME) and removed on `close`."""

    def __init__(self, root: Path, executable: Path | None) -> None:
        self.root = root
        self.executable = executable
        self._jobs: queue.Queue[tuple[Callable[[], Any], Future[Any]] | None] = queue.Queue()
        self._ready = threading.Event()
        self._error: Exception | None = None
        self._closed = False
        self.dead = False  # a call failed in a way that leaves the browser unusable
        self.browser: Browser
        self._thread = threading.Thread(target=self._loop, name="ecw-pdf-browser", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright

        self.root.mkdir(parents=True, exist_ok=True)
        try:
            with _ENV_LOCK:  # the driver puts the browser's temp profile in its temp folder
                saved = {k: os.environ.get(k) for k in _TEMP_VARS}
                os.environ.update({k: str(self.root) for k in _TEMP_VARS})
                try:
                    pw = sync_playwright().start()
                finally:
                    for k, v in saved.items():
                        if v is None:
                            os.environ.pop(k, None)
                        else:
                            os.environ[k] = v
            try:
                browser = pw.chromium.launch(
                    headless=True,
                    args=ChromiumRenderer.launch_args(),
                    executable_path=str(self.executable) if self.executable else None,
                )
            except PlaywrightError as e:
                pw.stop()
                raise PdfUnavailable(f"The PDF renderer could not start: {e.message}") from e
        except Exception as e:
            self._error = e
            _remove(self.root)  # before waking the caller, so nothing is left behind
            self._ready.set()
            return
        self.browser = browser
        self._ready.set()
        try:
            while (item := self._jobs.get()) is not None:
                fn, fut = item
                try:
                    fut.set_result(fn())
                except BaseException as e:
                    fut.set_exception(e)
        finally:
            try:
                browser.close()
            finally:
                pw.stop()
                _remove(self.root)

    def call(self, fn: Callable[[], Any], timeout: float = CALL_TIMEOUT) -> Any:
        self._ready.wait()
        if self._error is not None:
            raise self._error
        if self._closed or not self._thread.is_alive():
            raise RendererStopped("The PDF renderer has stopped. Export again to restart it.")
        fut: Future[Any] = Future()
        self._jobs.put((fn, fut))
        try:
            return fut.result(timeout=timeout)
        except FutureTimeout as e:
            self.dead = True
            raise RendererStopped("The PDF renderer did not answer. Export again.") from e

    def alive(self) -> bool:
        """The browser thread runs and Chromium is still connected (it can crash, or be
        stopped by other software, after a good start)."""
        if self.dead or self._closed or not self._thread.is_alive():
            return False
        try:
            return bool(self.call(self.browser.is_connected, timeout=30))
        except Exception:
            return False

    @property
    def browser_root(self) -> Path:
        return self.root

    def close(self) -> None:
        self._closed = True
        self._jobs.put(None)
        self._thread.join(timeout=60)


_TEMP_VARS = ("TMP", "TEMP", "TMPDIR")
_ENV_LOCK = threading.Lock()
_BROWSERS: dict[tuple[str, str], _Browser] = {}
_BROWSERS_LOCK = threading.Lock()


def _browser(executable: Path | None) -> _Browser:
    """The process's browser for this ECW_HOME, started on first use (user ruling, M10-T11:
    starting Chromium per report took 10-20 s on the target machine)."""
    from ecw.api.session import ecw_home

    key = (str(ecw_home()), str(executable or ""))
    with _BROWSERS_LOCK:
        b = _BROWSERS.get(key)
        if b is not None and b._error is None and not b.alive():
            b.close()  # crashed after a good start: replace it
            b = None
        if b is None or b._error is not None:
            root = ecw_home() / f".renderer-{os.getpid()}-{uuid.uuid4().hex[:6]}"
            b = _BROWSERS[key] = _Browser(root, executable)
    b._ready.wait()
    if b._error is not None:
        with _BROWSERS_LOCK:
            _BROWSERS.pop(key, None)
        raise b._error
    return b


# Every request any renderer blocked in this process (each report has its own renderer;
# the security tests read the whole record through a test-mode route).
_BLOCKED: list[str] = []


def blocked_requests() -> list[str]:
    return list(_BLOCKED)


def shutdown_renderers() -> None:
    """Close every browser and remove its temp folder (server shutdown, tests, exit)."""
    with _BROWSERS_LOCK:
        browsers = list(_BROWSERS.values())
        _BROWSERS.clear()
    for b in browsers:
        b.close()


atexit.register(shutdown_renderers)


@dataclass
class ChromiumRenderer:
    executable: Path | None = None
    blocked: list[str] = field(default_factory=list)
    browser_root: Path | None = None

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
    def session(self) -> Iterator[Callable[[Callable[[Page], Any]], Any]]:
        """A fresh in-memory (incognito) context for one report, offline, every request
        but ``data:``/``about:`` aborted and recorded; closed afterwards, so nothing of the
        report stays in the browser. Yields ``run(fn)``, which calls ``fn(page)`` in the
        browser's thread."""
        b = _browser(self.executable)
        self.browser_root = b.browser_root

        def open_page() -> tuple[Any, Page]:
            from playwright.sync_api import Route

            def guard(route: Route) -> None:
                url = route.request.url
                if url.startswith(("data:", "about:")):
                    route.continue_()
                else:
                    self.blocked.append(url)
                    _BLOCKED.append(url)
                    route.abort()

            ctx = b.browser.new_context(offline=True, service_workers="block")
            ctx.route("**/*", guard)
            return ctx, ctx.new_page()

        from playwright.sync_api import Error as PlaywrightError

        try:
            ctx, page = b.call(open_page)
        except PlaywrightError as e:  # Chromium went away: the next report relaunches it
            b.dead = True
            raise RendererStopped(f"The PDF renderer stopped: {e.message}") from e
        try:
            yield lambda fn: b.call(lambda: fn(page))
        finally:
            try:
                b.call(ctx.close)
            except (PlaywrightError, PdfUnavailable):
                b.dead = True

    @contextmanager
    def open(self, workdir: Path) -> Iterator[Print]:
        with self.session() as run:

            def print_pdf(doc: str, margins: dict[str, str]) -> bytes:
                def job(page: Page) -> bytes:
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

                result: bytes = run(job)
                return result

            yield print_pdf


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
            _BLOCKED.append(url)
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
CAPTURE_ATTEMPTS = 3


def _capture(page: Page, clip: dict[str, int], *, wait: float = 0.1) -> bytes:
    """One preview slice. Headless Chromium now and then answers a screenshot with
    "Unable to capture screenshot"; that one error is asked again, any other surfaces."""
    from playwright.sync_api import Error as PlaywrightError

    for attempt in range(1, CAPTURE_ATTEMPTS + 1):
        try:
            return page.screenshot(clip=cast("FloatRect", clip), full_page=True, type="png")
        except PlaywrightError as e:
            if "Unable to capture screenshot" not in e.message or attempt == CAPTURE_ATTEMPTS:
                raise
            time.sleep(wait * attempt)
    raise AssertionError("unreachable")  # pragma: no cover


def render_preview(
    doc: str, *, workdir: Path, renderer: ChromiumRenderer | None = None
) -> list[bytes]:
    """The HTML report as PNG slices, for the Report screen's preview: the app's CSP does
    not allow framing a document with inline styles, so the screen shows images of
    exactly the file that Export HTML writes."""
    r = renderer or ChromiumRenderer()

    def job(page: Page) -> list[bytes]:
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
            slices.append(_capture(page, clip))
        return slices

    with r.session() as run:
        out: list[bytes] = run(job)
        return out
