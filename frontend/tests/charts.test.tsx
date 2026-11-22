import { render } from "@testing-library/react";
import { scaleLinear } from "d3-scale";
import { describe, expect, it } from "vitest";
import { Frame } from "../src/charts/Frame";
import { Scatter } from "../src/charts/marks";
import { unpack } from "../src/charts/packed";

const table = { columns: ["fpr", "tpr"], rows: [[0, 0], [1, 1]] };

describe("chart frame", () => {
  for (const width of [260, 480, 731]) {
    it(`square plot area at width ${width}`, () => {
      const { getByTestId } = render(
        <Frame title="ROC" square width={width} table={table} testId="roc">{() => null}</Frame>,
      );
      const g = getByTestId("roc-plot");
      expect(Number(g.getAttribute("data-plot-width"))).toBe(Number(g.getAttribute("data-plot-height")));
      expect(Number(g.getAttribute("data-plot-width"))).toBeGreaterThan(0);
    });
  }

  it("has a title and a table alternative", () => {
    const { container } = render(<Frame title="ROC curve" width={400} table={table}>{() => null}</Frame>);
    const svg = container.querySelector("svg");
    const descId = svg?.getAttribute("aria-describedby") ?? "";
    const desc = container.querySelector(`[id="${descId}"]`);
    expect(desc?.tagName).toBe("TABLE");
    expect(desc?.querySelectorAll("tbody tr")).toHaveLength(2);
    const titleId = svg?.getAttribute("aria-labelledby") ?? "";
    expect(container.querySelector(`[id="${titleId}"]`)?.textContent).toBe("ROC curve");
    expect(svg?.querySelector("title")?.textContent).toBe("ROC curve");
  });
});

describe("markers", () => {
  it("incorrect predictions are hollow, correct ones filled", () => {
    const x = scaleLinear().domain([0, 1]).range([0, 100]);
    const { container } = render(
      <svg>
        <Scatter x={x} y={x} points={[
          { x: 0.1, y: 0.2, cls: 1, correct: true },
          { x: 0.3, y: 0.4, cls: 1, correct: false },
          { x: 0.5, y: 0.6, cls: 0, correct: true },
          { x: 0.7, y: 0.8, cls: 0, correct: false },
        ]} />
      </svg>,
    );
    const circles = [...container.querySelectorAll("circle")];
    expect(circles.map((c) => c.classList.contains("hollow"))).toEqual([false, true, false, true]);
    expect(circles.map((c) => c.classList.contains("series-true"))).toEqual([true, true, false, false]);
  });
});

describe("packed arrays", () => {
  it("decodes base64 little-endian float64 and int64", () => {
    const f = new Float64Array([0.5, -1.25, Infinity]);
    const b64 = btoa(String.fromCharCode(...new Uint8Array(f.buffer)));
    expect(unpack({ dtype: "float64", b64 })).toEqual([0.5, -1.25, Infinity]);
    const n = new BigInt64Array([3n, 70000n]);
    const b64i = btoa(String.fromCharCode(...new Uint8Array(n.buffer)));
    expect(unpack({ dtype: "int64", b64: b64i })).toEqual([3, 70000]);
    expect(unpack([1, null as unknown as number, "inf" as unknown as number])).toEqual([1, NaN, Infinity]);
  });
});
