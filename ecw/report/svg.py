"""Report charts as plain SVG (spec §10.3, §11.3; SPEC_NOTES N46).

The same SVG serves the HTML report (with a small tooltip script reading `data-tip`) and
the PDF (vector, selectable text). Every figure: a title that states the finding (the
caller passes the section's finding sentence), axis labels with units, a legend only
when it has more than one series, and a caption naming the data part. ROC and PR plots
are square with 0–1 axes and a dashed chance line. Colours come from the theme tokens.
Output is deterministic: coordinates are printed with fixed precision.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Sequence
from functools import cache
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from ecw.core.format import format_count, format_sig3, format_threshold

TOKENS = Path(__file__).parent / "templates" / "tokens.css"
FONT = "'Inter Variable', system-ui, sans-serif"
CHAR_W = 6.4  # average glyph width at 12 px
TITLE_CHAR_W = 7.4  # the same for the bold title, so it wraps before the edge

Points = Sequence[float]
Scale = Callable[[float], float]


@cache
def colors() -> dict[str, str]:
    """The light theme's tokens (the report is printed light)."""
    light = TOKENS.read_text(encoding="utf-8").split(':root[data-theme="dark"]')[0]
    return dict(re.findall(r"--([a-z-]+):\s*(#[0-9a-fA-F]{6})", light))


def _n(v: float) -> str:
    out = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if out in ("-0", "") else out


def _attrs(**kw: object) -> str:
    """``class_`` → ``class``, ``stroke_width`` → ``stroke-width``; floats as ``_n``."""
    out = []
    for k, v in kw.items():
        if v is None:
            continue
        name = k.rstrip("_").replace("_", "-")
        value = _n(v) if isinstance(v, float) else str(v)
        out.append(f" {name}={quoteattr(value)}")
    return "".join(out)


def _el(tag: str, **kw: object) -> str:
    return f"<{tag}{_attrs(**kw)}/>"


def _text(s: str, **kw: object) -> str:
    return f"<text{_attrs(**kw)}>{escape(s)}</text>"


def _wrap(text: str, width: int) -> list[str]:
    lines: list[str] = []
    line = ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}" if line else word
    return lines + [line] if line else lines


class _Figure:
    left = 64.0

    def __init__(self, width: float, plot_w: float, plot_h: float, title: str) -> None:
        self.parts: list[str] = []
        self.title = title
        self.lines = _wrap(title, int((width - self.left) / TITLE_CHAR_W))
        self.top = 14.0 + 16.0 * len(self.lines) + 8.0
        self.width, self.plot_w, self.plot_h = width, plot_w, plot_h
        self.height = self.top + plot_h + 64.0

    @property
    def bottom(self) -> float:
        return self.top + self.plot_h

    def add(self, s: str) -> None:
        self.parts.append(s)

    def frame(self, xs: Sequence[tuple[float, str]], ys: Sequence[tuple[float, str]]) -> None:
        """Plot area, grid and tick labels; tick positions are in pixels."""
        c = colors()
        L, T, W, H = self.left, self.top, self.plot_w, self.plot_h
        self.add(
            _el("rect", class_="plot-area", x=L, y=T, width=W, height=H, fill="none",
                stroke=c["chart-axis"])
        )  # fmt: skip
        for px, label in xs:
            self.add(_el("line", x1=px, y1=T, x2=px, y2=T + H, stroke=c["grid-line"]))
            self.add(
                _text(label, x=px, y=T + H + 15.0, text_anchor="middle", fill=c["chart-axis"],
                      font_size=10)
            )  # fmt: skip
        for py, label in ys:
            self.add(_el("line", x1=L, y1=py, x2=L + W, y2=py, stroke=c["grid-line"]))
            self.add(
                _text(label, x=L - 6.0, y=py + 3.0, text_anchor="end", fill=c["chart-axis"],
                      font_size=10)
            )  # fmt: skip

    def render(
        self, x_label: str, y_label: str, part: str, legend: Sequence[tuple[str, str]]
    ) -> str:
        c = colors()
        L, T, W, H = self.left, self.top, self.plot_w, self.plot_h
        tail = [
            _text(x_label, class_="axis-label", x=L + W / 2, y=T + H + 34.0, text_anchor="middle"),
            _text(y_label, class_="axis-label", x=14.0, y=T + H / 2, text_anchor="middle",
                  transform=f"rotate(-90 14 {_n(T + H / 2)})"),
            _text(f"Data: {part}.", class_="caption", x=L, y=T + H + 54.0, fill=c["text-muted"]),
        ]  # fmt: skip
        if len(legend) > 1:  # spec §11.3: a legend only with more than one series
            # rows below the caption: never on top of the data, never past the edge
            items, x, y = [], L, T + H + 66.0
            for name, colour in legend:
                w = 24.0 + CHAR_W * len(name)
                if x > L and x + w > self.width - 8.0:
                    x, y = L, y + 16.0
                items.append(_el("rect", x=x, y=y, width=10, height=10, fill=colour))
                items.append(_text(name, x=x + 14.0, y=y + 9.0))
                x += w
            tail.append(f'<g class="legend">{"".join(items)}</g>')
            self.height = y + 24.0
        spans = "".join(
            f"<tspan{_attrs(x=L, dy='0' if i == 0 else '16')}>{escape(line)}</tspan>"
            for i, line in enumerate(self.lines)
        )
        head = (
            f'<svg xmlns="http://www.w3.org/2000/svg"{_attrs(width=self.width, height=self.height)}'
            f' viewBox="0 0 {_n(self.width)} {_n(self.height)}" role="img"'
            f"{_attrs(font_family=FONT, font_size=12, fill=c['text'])}>"
            f"<title>{escape(self.title)}</title>"
            f'<text class="chart-title"{_attrs(x=L, y=18.0)} font-weight="600">{spans}</text>'
        )
        return head + "".join(self.parts) + "".join(tail) + "</svg>"


def _nice_ticks(lo: float, hi: float, n: int = 5) -> list[float]:
    if not (math.isfinite(lo) and math.isfinite(hi)) or hi <= lo:
        return [lo]
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    ticks, t = [], math.ceil(lo / step) * step
    while t <= hi + step * 1e-9:
        ticks.append(round(t, 12))
        t += step
    return ticks


def _path(points: Sequence[tuple[float, float]]) -> str:
    return "M" + " L".join(f"{_n(x)} {_n(y)}" for x, y in points)


def _thin(n: int, keep: int = 60) -> list[int]:
    if n <= keep:
        return list(range(n))
    return sorted({round(i * (n - 1) / (keep - 1)) for i in range(keep)})


# --- unit-square charts: ROC and PR --------------------------------------------------------

SIDE = 300.0
UNIT_TICKS = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)
SERIES = ("accent", "class-false", "ok-text", "chart-axis")  # distinct hues, then grey


def _unit_figure(title: str) -> tuple[_Figure, Scale, Scale]:
    f = _Figure(SIDE + 80.0, SIDE, SIDE, title)

    def sx(v: float) -> float:
        return f.left + v * SIDE

    def sy(v: float) -> float:
        return f.top + (1 - v) * SIDE

    f.frame([(sx(t), f"{t:.1f}") for t in UNIT_TICKS], [(sy(t), f"{t:.1f}") for t in UNIT_TICKS])
    return f, sx, sy


def _point(f: _Figure, px: float, py: float, tip: str) -> None:
    """The operating point: a large marker with a crosshair to both axes (spec §10.3)."""
    c = colors()
    dash = dict(stroke=c["chart-axis"], stroke_dasharray="2 2")
    f.add(_el("line", class_="crosshair", x1=f.left, y1=py, x2=px, y2=py, **dash))
    f.add(_el("line", class_="crosshair", x1=px, y1=py, x2=px, y2=f.bottom, **dash))
    f.add(_el("circle", class_="op-point", cx=px, cy=py, r=6, fill=c["accent"], data_tip=tip))


def _curve(f: _Figure, sx: Scale, sy: Scale, pts: list[tuple[float, float]], colour: str,
           tip: Callable[[float, float], str]) -> None:  # fmt: skip
    f.add(
        _el("path", class_="curve", d=_path([(sx(x), sy(y)) for x, y in pts]), fill="none",
            stroke=colour, stroke_width=2)
    )  # fmt: skip
    for k in _thin(len(pts)):
        x, y = pts[k]
        f.add(
            _el("circle", class_="tip", cx=sx(x), cy=sy(y), r=4, fill="transparent",
                data_tip=tip(x, y))
        )  # fmt: skip


def roc(
    curves: Sequence[tuple[str, Points, Points]],
    *,
    title: str,
    part: str,
    point: tuple[float, float] | None = None,
    band: tuple[Points, Points, Points] | None = None,
) -> str:
    c = colors()
    f, sx, sy = _unit_figure(title)
    if band is not None:
        grid, lower, upper = band
        poly = [(sx(g), sy(u)) for g, u in zip(grid, upper, strict=True)]
        poly += [(sx(g), sy(lo)) for g, lo in reversed(list(zip(grid, lower, strict=True)))]
        band_d = _path(poly) + " Z"
        f.add(_el("path", class_="band", d=band_d, fill=c["accent"], fill_opacity="0.15"))
    f.add(
        _el("line", class_="chance", x1=sx(0.0), y1=sy(0.0), x2=sx(1.0), y2=sy(1.0),
            stroke=c["chance"], stroke_dasharray="4 4")
    )  # fmt: skip
    legend = []
    for i, (name, fpr, tpr) in enumerate(curves):
        colour = c[SERIES[i % len(SERIES)]]
        legend.append((name, colour))

        def tip(x: float, y: float, name: str = name) -> str:
            return f"{name}: FPR {format_sig3(x)}, TPR {format_sig3(y)}"

        _curve(f, sx, sy, list(zip(fpr, tpr, strict=True)), colour, tip)
    if point is not None:
        x, y = point
        _point(f, sx(x), sy(y), f"FPR {format_sig3(x)}, TPR {format_sig3(y)}")
    return f.render("False positive rate (FPR, 0–1)", "True positive rate (TPR, 0–1)", part, legend)


def pr(
    recall: Points,
    precision: Points,
    *,
    title: str,
    part: str,
    chance: float,
    point: tuple[float, float] | None = None,
) -> str:
    c = colors()
    f, sx, sy = _unit_figure(title)
    f.add(
        _el("line", class_="chance", x1=sx(0.0), y1=sy(chance), x2=sx(1.0), y2=sy(chance),
            stroke=c["chance"], stroke_dasharray="4 4")
    )  # fmt: skip

    def tip(x: float, y: float) -> str:
        return f"Recall {format_sig3(x)}, precision {format_sig3(y)}"

    _curve(f, sx, sy, list(zip(recall, precision, strict=True)), c["accent"], tip)
    if point is not None:
        x, y = point
        _point(f, sx(x), sy(y), tip(x, y))
    return f.render("Recall (TPR, 0–1)", "Precision (0–1)", part, [("PR", c["accent"])])


# --- histograms and bars -------------------------------------------------------------------

WIDE, TALL = 460.0, 220.0


def _bars_figure(title: str, lo: float, hi: float, ymax: float) -> tuple[_Figure, Scale, Scale]:
    f = _Figure(WIDE + 80.0, WIDE, TALL, title)
    span = hi - lo or 1.0

    def sx(v: float) -> float:
        return f.left + (v - lo) / span * WIDE

    def sy(v: float) -> float:
        return f.top + (1 - v / (ymax or 1.0)) * TALL

    f.frame(
        [(sx(t), format_threshold(t)) for t in _nice_ticks(lo, hi) if lo <= t <= hi],
        [(sy(t), format_count(t)) for t in _nice_ticks(0.0, ymax or 1.0, 4)],
    )
    return f, sx, sy


def _bars(f: _Figure, sx: Scale, sy: Scale, edges: Points, counts: Points, cls: str,
          colour: str, what: str) -> None:  # fmt: skip
    for i, n in enumerate(counts):
        a, b = float(edges[i]), float(edges[i + 1])
        x0, x1, y = sx(a), sx(b), sy(float(n))
        tip = f"{format_threshold(a)} to {format_threshold(b)}: {format_count(n)} {what}"
        f.add(
            _el("rect", class_=cls, x=x0, y=y, width=max(0.0, x1 - x0), height=f.bottom - y,
                fill=colour, fill_opacity="0.55", data_tip=tip)
        )  # fmt: skip


def histogram(
    *,
    edges: Points,
    pos: Points,
    neg: Points,
    feature: str,
    title: str,
    part: str,
    threshold: float | None = None,
    band: tuple[float | None, float | None] | None = None,
) -> str:
    c = colors()
    lo, hi = float(edges[0]), float(edges[-1])
    f, sx, sy = _bars_figure(title, lo, hi, float(max([*pos, *neg, 1])))
    _bars(f, sx, sy, edges, neg, "bar-false", c["class-false"], "false events")
    _bars(f, sx, sy, edges, pos, "bar-true", c["class-true"], "true events")
    if threshold is not None and math.isfinite(threshold) and lo <= threshold <= hi:
        tx = sx(threshold)
        f.add(
            _el("line", class_="threshold", x1=tx, y1=f.top, x2=tx, y2=f.bottom, stroke=c["text"],
                stroke_width=2, data_tip=f"threshold {format_threshold(threshold)}")
        )  # fmt: skip
    for edge in band or ():
        if edge is not None and math.isfinite(edge) and lo <= edge <= hi:
            ex = sx(edge)
            f.add(
                _el("line", class_="band-edge", x1=ex, y1=f.top, x2=ex, y2=f.bottom,
                    stroke=c["text"], stroke_width=2,
                    data_tip=f"band edge {format_threshold(edge)}")
            )  # fmt: skip
    legend = [("true events", c["class-true"]), ("false events", c["class-false"])]
    return f.render(f"{feature} (original units)", "Events (count)", part, legend)


def stability(*, edges: Points, counts: Points, title: str, part: str) -> str:
    c = colors()
    lo, hi = float(edges[0]), float(edges[-1])
    f, sx, sy = _bars_figure(title, lo, hi, float(max([*counts, 1])))
    _bars(f, sx, sy, edges, counts, "bar", c["accent"], "resamples")
    legend = [("thresholds", c["accent"])]
    return f.render("Chosen threshold (feature units)", "Resamples (count)", part, legend)


def coefficients(terms: Sequence[tuple[str, float]], *, title: str, part: str) -> str:
    c = colors()
    vmax = max([abs(v) for _, v in terms] + [1e-12])
    row = 22.0
    f = _Figure(WIDE + 80.0, WIDE, max(row * len(terms), row), title)
    mid = f.left + WIDE / 2

    def sx(v: float) -> float:
        return mid + v / vmax * (WIDE / 2 - 8.0)

    f.frame([(sx(t), format_sig3(t)) for t in (-vmax, 0.0, vmax)], [])
    for i, (name, v) in enumerate(terms):
        y = f.top + i * row + 4.0
        x0, x1 = sorted((mid, sx(v)))
        colour = c["class-true"] if v >= 0 else c["class-false"]
        f.add(
            _el("rect", class_="bar", x=x0, y=y, width=x1 - x0, height=row - 8.0, fill=colour,
                data_tip=f"{name}: {format_sig3(v)}")
        )  # fmt: skip
        f.add(_text(name, x=f.left + 4.0, y=y + row - 10.0, font_size=10))
    legend = [("coefficient", c["accent"])]
    return f.render("Coefficient (score per unit of the term)", "Term (model input)", part, legend)
