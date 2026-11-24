import { describe, expect, it } from "vitest";
import cases from "../../tests/fixtures/format_cases.json";
import generated from "../../tests/fixtures/format_vectors_generated.json";
import {
  formatCi,
  formatCount,
  formatRate,
  formatThreshold,
  operatingPointSentence,
} from "../src/format/format";

const num = (v: number | string | null): number =>
  v === null ? NaN : typeof v === "string" ? Number(v === "inf" ? Infinity : v === "-inf" ? -Infinity : v) : v;

for (const [label, file] of [["shared cases", cases], ["generated vectors", generated]] as const) {
  describe(`formatting: ${label}`, () => {
    it("rates", () => {
      for (const c of file.rate) {
        expect(formatRate(num(c.value), "guided"), String(c.value)).toBe(c.guided);
        expect(formatRate(num(c.value), "expert"), String(c.value)).toBe(c.expert);
      }
    });
    it("confidence intervals", () => {
      for (const c of file.ci) {
        expect(formatCi(num(c.low), num(c.high), "guided")).toBe(c.guided);
        expect(formatCi(num(c.low), num(c.high), "expert")).toBe(c.expert);
      }
    });
    it("counts", () => {
      for (const c of file.count) expect(formatCount(c.value)).toBe(c.text);
    });
    it("thresholds", () => {
      for (const c of file.threshold) {
        const v = num(c.value as number | string | null);
        expect(formatThreshold(v, num(c.low), num(c.high)), `${c.value} (${c.low}, ${c.high})`).toBe(c.text);
      }
    });
  });
}

describe("operating-point sentence", () => {
  it("matches the engine", () => {
    for (const c of generated.sentence) expect(operatingPointSentence(c.tpr, c.fpr)).toBe(c.text);
    expect(operatingPointSentence(0.91, 0.023)).toBe(
      "At this threshold, out of 1,000 false events, 23 are flagged as true; out of 100 true events, 91 are caught.",
    );
  });
});
