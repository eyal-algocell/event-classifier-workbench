import { describe, expect, it } from "vitest";
import { endIndex, orderBand, pixelToValue, snapIndex, stepIndex } from "../src/screens/single/geometry";

// an upper-direction grid, strictest first: +inf, midpoints descending, -inf
const grid = [Infinity, 4.5, 3.5, 2.5, 1.5, -Infinity];

describe("threshold drag geometry", () => {
  it("maps pixel to value to the nearest grid index", () => {
    const v = pixelToValue(150, 400, 0, 8); // 3.0
    expect(v).toBeCloseTo(3);
    expect(snapIndex(grid, v, 1, 5)).toBe(2); // 3.0 is nearer 3.5 than 2.5? tie → first found
    expect(snapIndex(grid, 2.6, 1, 5)).toBe(3);
    expect(snapIndex(grid, 4.4, 1, 5)).toBe(1);
  });

  it("beyond the data calls nothing or everything", () => {
    expect(snapIndex(grid, 9, 1, 5)).toBe(0); // +inf: nothing called true (upper)
    expect(snapIndex(grid, -3, 1, 5)).toBe(5); // -inf: everything
  });

  it("arrow steps move one grid value; shift steps ten (clamped)", () => {
    expect(stepIndex(grid, 3, 1)).toBe(2); // 2.5 -> 3.5
    expect(stepIndex(grid, 3, -1)).toBe(4); // 2.5 -> 1.5
    expect(stepIndex(grid, 3, 10)).toBe(0); // clamped at +inf
    expect(stepIndex(grid, 3, -10)).toBe(5);
    expect(endIndex(grid, true)).toBe(0);
    expect(endIndex(grid, false)).toBe(5);
  });

  it("a lower-direction grid steps the same way in value order", () => {
    const lower = [-Infinity, 1.5, 2.5, 3.5, Infinity];
    expect(stepIndex(lower, 2, 1)).toBe(3);
    expect(stepIndex(lower, 2, -1)).toBe(1);
  });

  it("band edges keep a <= b", () => {
    expect(orderBand(3, 1)).toEqual([1, 3]);
    expect(orderBand(-1, 2)).toEqual([-1, 2]);
  });
});
