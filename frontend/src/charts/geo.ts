import type { ContourMultiPolygon } from "d3-contour";

/** SVG path for a d3-contour MultiPolygon, mapping grid coordinates through `toPx`. */
export function geoPath(c: ContourMultiPolygon, toPx: (x: number, y: number) => [number, number]): string {
  let d = "";
  for (const polygon of c.coordinates) {
    for (const ring of polygon) {
      ring.forEach((pt, i) => {
        const [px, py] = toPx(pt[0] ?? 0, pt[1] ?? 0);
        d += `${i === 0 ? "M" : "L"}${px.toFixed(1)},${py.toFixed(1)}`;
      });
      d += "Z";
    }
  }
  return d;
}
