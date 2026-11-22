/**
 * Number formatting (spec §10.3), identical to ecw.core.format: both are pinned by
 * tests/fixtures/format_cases.json and the generated vectors (N44).
 *
 * Python rounds exact ties to even on the exact binary value; JavaScript's toFixed and
 * toPrecision round ties up. This module therefore rounds from the exact decimal
 * expansion of each double (BigInt arithmetic) instead of using those methods.
 */
export type Mode = "guided" | "expert";
export const DASH = "—";

interface Exact {
  neg: boolean;
  digits: bigint; // value = digits · 10^-scale
  scale: number;
}

function exact(x: number): Exact {
  const neg = x < 0 || Object.is(x, -0);
  const view = new DataView(new ArrayBuffer(8));
  view.setFloat64(0, Math.abs(x));
  const bits = view.getBigUint64(0);
  const expBits = Number((bits >> 52n) & 0x7ffn);
  let mant = bits & ((1n << 52n) - 1n);
  let e: number;
  if (expBits === 0) e = -1074;
  else {
    mant |= 1n << 52n;
    e = expBits - 1075;
  }
  if (e >= 0) return { neg, digits: mant << BigInt(e), scale: 0 };
  return { neg, digits: mant * 5n ** BigInt(-e), scale: -e };
}

/** N such that N · 10^-d is x rounded half-to-even at d decimals (d may be negative). */
function roundHalfEven(x: number, d: number): { neg: boolean; n: bigint } {
  const { neg, digits, scale } = exact(x);
  if (d >= scale) return { neg, n: digits * 10n ** BigInt(d - scale) };
  const div = 10n ** BigInt(scale - d);
  let q = digits / div;
  const r2 = (digits % div) * 2n;
  if (r2 > div || (r2 === div && q % 2n === 1n)) q += 1n;
  return { neg, n: q };
}

function fixedFrom(neg: boolean, n: bigint, d: number): string {
  let s: string;
  if (d <= 0) s = (n * 10n ** BigInt(-d)).toString();
  else {
    const t = n.toString().padStart(d + 1, "0");
    s = `${t.slice(0, -d)}.${t.slice(-d)}`;
  }
  const zero = n === 0n;
  return neg && !zero ? `-${s}` : s;
}

/** Python f"{x:.{d}f}" (d >= 0). */
function toFixedPy(x: number, d: number): string {
  const { neg, n } = roundHalfEven(x, d);
  return fixedFrom(neg, n, d);
}

function decimalExponent(x: number): number {
  const { digits, scale } = exact(x);
  return digits.toString().length - 1 - scale;
}

function stripZeros(s: string): string {
  return s.includes(".") ? s.replace(/0+$/, "").replace(/\.$/, "") : s;
}

/** Python f"{x:.{p}g}". */
function gFormat(x: number, p: number): string {
  if (x === 0) return Object.is(x, -0) ? "-0" : "0";
  let e0 = decimalExponent(x);
  let { neg, n } = roundHalfEven(x, p - 1 - e0);
  if (n.toString().length > p) {
    e0 += 1;
    ({ neg, n } = roundHalfEven(x, p - 1 - e0));
  }
  if (e0 >= -4 && e0 < p) return stripZeros(fixedFrom(neg, n, p - 1 - e0));
  const ds = n.toString();
  const mant = stripZeros(ds.length > 1 ? `${ds[0]}.${ds.slice(1)}` : ds);
  const sign = e0 < 0 ? "-" : "+";
  return `${neg ? "-" : ""}${mant}e${sign}${String(Math.abs(e0)).padStart(2, "0")}`;
}

/** Python repr(float): shortest round-trip digits, exponent below 1e-4 or from 1e16. */
function pyRepr(x: number): string {
  const m = /^(-?)(\d+)(?:\.(\d+))?(?:e([+-]\d+))?$/.exec(String(x));
  if (!m) return String(x);
  const sign = m[1] ?? "";
  const intPart = m[2] ?? "0";
  const frac = m[3] ?? "";
  const exp10 = Number(m[4] ?? "0");
  let digits = (intPart + frac).replace(/^0+/, "");
  const lead = (intPart + frac).length - (intPart + frac).replace(/^0+/, "").length;
  const decpt = intPart.length + exp10 - lead; // value = 0.digits × 10^decpt
  digits = digits.replace(/0+$/, "") || "0";
  if (decpt > 16 || decpt < -3) {
    const mant = digits.length > 1 ? `${digits[0]}.${digits.slice(1)}` : `${digits}.0`;
    const e = decpt - 1;
    return `${sign}${mant.replace(/\.0$/, "")}e${e < 0 ? "-" : "+"}${String(Math.abs(e)).padStart(2, "0")}`;
  }
  if (decpt <= 0) return `${sign}0.${"0".repeat(-decpt)}${digits}`;
  if (decpt >= digits.length) return `${sign}${digits}${"0".repeat(decpt - digits.length)}.0`;
  return `${sign}${digits.slice(0, decpt)}.${digits.slice(decpt)}`;
}

function sig3(v: number): string {
  if (v === 0) return "0";
  const exp = Math.floor(Math.log10(Math.abs(v)));
  let decimals = 2 - exp;
  let { neg, n } = roundHalfEven(v, decimals);
  const r = Number(fixedFrom(neg, n, decimals));
  if (r !== 0 && Math.floor(Math.log10(Math.abs(r))) !== exp) {
    decimals -= 1;
    ({ neg, n } = roundHalfEven(v, decimals));
  }
  return fixedFrom(neg, n, decimals);
}

function pct(v: number): string {
  const p = v * 100;
  if (Math.abs(p) > 0 && Math.abs(p) < 0.1) return gFormat(p, 1);
  return toFixedPy(p, 1);
}

const undefinedValue = (v: number | null | undefined): boolean =>
  v === null || v === undefined || Number.isNaN(v);

export function formatRate(v: number | null | undefined, mode: Mode): string {
  if (undefinedValue(v)) return DASH;
  return mode === "guided" ? `${pct(v as number)}%` : sig3(v as number);
}

export function formatCi(low: number | null | undefined, high: number | null | undefined, mode: Mode): string {
  const one = (v: number | null | undefined) =>
    undefinedValue(v) ? DASH : mode === "guided" ? pct(v as number) : sig3(v as number);
  return `[${one(low)}, ${one(high)}]`;
}

export function formatCount(n: number | null | undefined): string {
  if (undefinedValue(n)) return DASH;
  const s = Math.trunc(n as number).toString();
  const neg = s.startsWith("-");
  const body = neg ? s.slice(1) : s;
  return (neg ? "-" : "") + body.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
}

export function formatThreshold(t: number | null | undefined, low = NaN, high = NaN): string {
  if (undefinedValue(t)) return DASH;
  let v = (t as number) + 0;
  if (Object.is(v, -0)) v = 0;
  if (!Number.isFinite(v)) return v > 0 ? "∞" : "−∞";
  const gaps = [low, high].filter((b) => Number.isFinite(b)).map((b) => Math.abs(v - b));
  const tol = gaps.length ? 0.05 * Math.min(...gaps) * 2 : Math.abs(v) * 1e-6;
  for (let sig = 1; sig < 18; sig++) {
    const s = gFormat(v, sig);
    const back = Number(s);
    if (Math.abs(back - v) <= tol && (Number.isNaN(low) || back > low) && (Number.isNaN(high) || back < high)) {
      return s;
    }
  }
  return pyRepr(v);
}

export function formatSig3(v: number): string {
  const x = v + 0;
  if (!Number.isFinite(x)) return x > 0 ? "∞" : "−∞";
  return sig3(x);
}

/** Python round(): half to even on the exact value. */
function roundInt(x: number): number {
  return Number(roundHalfEven(x, 0).n) * (x < 0 ? -1 : 1);
}

export function operatingPointSentence(tpr: number, fpr: number): string {
  const alarms = roundInt(fpr * 1000);
  const caught = roundInt(tpr * 100);
  return (
    `At this threshold, out of 1,000 false events, ${formatCount(alarms)} ${alarms === 1 ? "is" : "are"} ` +
    `flagged as true; out of 100 true events, ${caught} ${caught === 1 ? "is" : "are"} caught.`
  );
}
