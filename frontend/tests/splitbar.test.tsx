import { describe, expect, it } from "vitest";
import { fromTyped, moveDivider, snap5 } from "../src/screens/split/splitModel";

const base = { train: 60, validation: 20, test: 20 };

describe("split bar", () => {
  it("a divider drag snaps to 5%", () => {
    expect(snap5(62.4)).toBe(60);
    expect(snap5(63)).toBe(65);
    expect(moveDivider(base, 0, 67.6)).toEqual({ train: 70, validation: 10, test: 20 });
    expect(moveDivider(base, 1, 91)).toEqual({ train: 60, validation: 30, test: 10 });
  });

  it("typed 61/19/20 is kept", () => {
    expect(fromTyped(61, 19, 20)).toEqual({ train: 61, validation: 19, test: 20 });
    expect(typeof fromTyped(50, 20, 20)).toBe("string");
    expect(typeof fromTyped(100, 0, 0)).toBe("string");
  });

  it("dividers cannot cross and every part keeps 5%", () => {
    expect(moveDivider(base, 0, 95)).toEqual({ train: 75, validation: 5, test: 20 });
    expect(moveDivider(base, 1, 10)).toEqual({ train: 60, validation: 5, test: 35 });
    expect(moveDivider(base, 0, -20)).toEqual({ train: 5, validation: 75, test: 20 });
    expect(moveDivider(base, 1, 120)).toEqual({ train: 60, validation: 35, test: 5 });
  });
});
