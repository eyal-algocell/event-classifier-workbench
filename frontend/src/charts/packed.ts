import type { Packed } from "../api/types";

/** Decode the API's arrays: plain lists, or base64 little-endian above 5,000 values. */
export function unpack(p: Packed | undefined | null): number[] {
  if (!p) return [];
  if (Array.isArray(p)) return p.map((v) => (v === null ? NaN : (v as unknown) === "inf" ? Infinity : (v as unknown) === "-inf" ? -Infinity : v));
  const bin = atob(p.b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const view = new DataView(bytes.buffer);
  const out: number[] = [];
  for (let i = 0; i < bytes.length; i += 8) {
    out.push(p.dtype === "float64" ? view.getFloat64(i, true) : Number(view.getBigInt64(i, true)));
  }
  return out;
}
