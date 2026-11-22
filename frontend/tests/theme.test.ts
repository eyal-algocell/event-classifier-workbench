import { describe, expect, it } from "vitest";
import tokens from "../src/theme/tokens.json";
import { cssForTheme, THEMES } from "../src/theme/tokens";

// --- colour maths, written here independently of the app (WCAG 2.1, CIE Lab, Machado 2009)
function hexToRgb(hex: string): [number, number, number] {
  const h = hex.replace("#", "");
  return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) / 255) as [number, number, number];
}
const lin = (c: number) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
function luminance(hex: string): number {
  const [r, g, b] = hexToRgb(hex);
  return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
}
function contrast(a: string, b: string): number {
  const la = luminance(a);
  const lb = luminance(b);
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}
function toLab(rgbLin: [number, number, number]): [number, number, number] {
  const [r, g, b] = rgbLin;
  const x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047;
  const y = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  const z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883;
  const f = (t: number) => (t > 216 / 24389 ? Math.cbrt(t) : (24389 / 27 * t + 16) / 116);
  return [116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))];
}
// Machado, Oliveira & Fernandes (2009), severity 1.0, applied to linear RGB
const DEUTAN: M3 = [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.01182, 0.04294, 0.968881]];
const PROTAN: M3 = [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]];
type M3 = readonly (readonly [number, number, number])[];
function simulate(hex: string, m: M3 | null): [number, number, number] {
  const [r, g, b] = hexToRgb(hex);
  const c: [number, number, number] = [lin(r), lin(g), lin(b)];
  if (!m) return c;
  const out = m.map(([x, y, z]) => Math.min(1, Math.max(0, x * c[0] + y * c[1] + z * c[2])));
  return [out[0] ?? 0, out[1] ?? 0, out[2] ?? 0];
}
function deltaE(a: string, b: string, m: M3 | null): number {
  const [l1, a1, b1] = toLab(simulate(a, m));
  const [l2, a2, b2] = toLab(simulate(b, m));
  return Math.hypot(l1 - l2, a1 - a2, b1 - b2);
}

describe("design tokens", () => {
  for (const name of THEMES) {
    const t = tokens.themes[name];
    it(`${name}: body text pairs reach WCAG AA 4.5:1`, () => {
      for (const [fg, bg] of tokens.textPairs) {
        const c = contrast(t[fg as keyof typeof t], t[bg as keyof typeof t]);
        expect(c, `${name} ${fg} on ${bg} = ${c.toFixed(2)}`).toBeGreaterThanOrEqual(4.5);
      }
    });
    it(`${name}: chart marks and large text reach 3:1 on the surface`, () => {
      for (const mark of tokens.markTokens) {
        for (const bg of ["bg", "surface"]) {
          const c = contrast(t[mark as keyof typeof t], t[bg as keyof typeof t]);
          expect(c, `${name} ${mark} on ${bg} = ${c.toFixed(2)}`).toBeGreaterThanOrEqual(3);
        }
      }
    });
    it(`${name}: the two class colours stay apart under colour-vision deficiency`, () => {
      for (const [label, m] of [["normal", null], ["deuteranopia", DEUTAN], ["protanopia", PROTAN]] as const) {
        const d = deltaE(t.classTrue, t.classFalse, m);
        expect(d, `${name} ${label} ΔE = ${d.toFixed(1)}`).toBeGreaterThanOrEqual(20);
      }
    });
  }

  it("has exactly two class colours", () => {
    for (const name of THEMES) {
      const keys = Object.keys(tokens.themes[name]).filter((k) => k.startsWith("class"));
      expect(keys.sort()).toEqual(["classFalse", "classTrue"]);
    }
  });

  it("uses one font family and tabular figures for tables", () => {
    expect(tokens.font.family).toBe("Inter Variable");
    const css = cssForTheme("light");
    expect(css).toContain('--font-family: "Inter Variable"');
    expect(tokens.font.tableNumeric).toBe("tabular-nums");
  });
});

describe("generated tokens.css", () => {
  it("matches tokens.json", async () => {
    const { readFileSync } = await import("node:fs");
    const { themeCss } = await import("../src/theme/tokens");
    const file = readFileSync("src/theme/tokens.css", "utf8");
    expect(file).toBe(`/* Generated from tokens.json by scripts/export-tokens.mjs. Do not edit. */\n${themeCss()}\n`);
  });
});
