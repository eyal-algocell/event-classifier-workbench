import { useState, type RefObject } from "react";
import type { TableAlt } from "./Frame";

const STYLE_PROPS = ["fill", "stroke", "stroke-width", "stroke-dasharray", "opacity", "font-size",
  "font-family", "font-weight", "text-anchor", "dominant-baseline"];

/** A standalone copy of the chart: computed colours inlined, no references outside it. */
export function serializeSvg(svg: SVGSVGElement): string {
  const clone = svg.cloneNode(true) as SVGSVGElement;
  const src = svg.querySelectorAll("*");
  const dst = clone.querySelectorAll("*");
  src.forEach((el, i) => {
    const target = dst[i];
    if (!target) return;
    const cs = getComputedStyle(el);
    for (const p of STYLE_PROPS) {
      const v = cs.getPropertyValue(p);
      if (v) target.setAttribute(p, v);
    }
    target.removeAttribute("class");
  });
  clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  const bg = getComputedStyle(document.body).backgroundColor;
  const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
  rect.setAttribute("width", "100%");
  rect.setAttribute("height", "100%");
  rect.setAttribute("fill", bg);
  clone.insertBefore(rect, clone.firstChild);
  return new XMLSerializer().serializeToString(clone);
}

export function tableCsv(t: TableAlt): string {
  const cell = (v: string | number) => {
    const s = String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return [t.columns, ...t.rows].map((r) => r.map(cell).join(",")).join("\n") + "\n";
}

function download(name: string, blob: Blob) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "chart";

export function ExportMenu({ svgRef, title, table }: { svgRef: RefObject<SVGSVGElement | null>; title: string; table: TableAlt }) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const svg = () => svgRef.current;
  const exportSvg = () => {
    const el = svg();
    if (el) download(`${slug(title)}.svg`, new Blob([serializeSvg(el)], { type: "image/svg+xml" }));
  };
  const exportPng = () => {
    const el = svg();
    if (!el) return;
    const w = Number(el.getAttribute("width"));
    const h = Number(el.getAttribute("height"));
    const img = new Image();
    const url = URL.createObjectURL(new Blob([serializeSvg(el)], { type: "image/svg+xml" }));
    img.onload = () => {
      const c = document.createElement("canvas");
      c.width = w * 2;
      c.height = h * 2;
      const ctx = c.getContext("2d");
      if (!ctx) return;
      ctx.scale(2, 2);
      ctx.drawImage(img, 0, 0, w, h);
      URL.revokeObjectURL(url);
      c.toBlob((b) => b && download(`${slug(title)}.png`, b), "image/png");
    };
    img.src = url;
  };
  const copyCsv = async () => {
    await navigator.clipboard.writeText(tableCsv(table));
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };
  return (
    <span className="export-menu">
      <button type="button" className="link" aria-expanded={open} aria-haspopup="menu"
        data-testid="chart-export" onClick={() => setOpen(!open)}>
        Export
      </button>
      {open && (
        <span role="menu" className="row">
          <button type="button" role="menuitem" data-testid="export-svg" onClick={exportSvg}>Export SVG</button>
          <button type="button" role="menuitem" data-testid="export-png" onClick={exportPng}>Export PNG</button>
          <button type="button" role="menuitem" data-testid="export-csv" onClick={() => void copyCsv()}>
            {copied ? "Copied" : "Copy data as CSV"}
          </button>
        </span>
      )}
    </span>
  );
}
