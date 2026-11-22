// Writes the design tokens as CSS for the app (src/theme/tokens.css) and the report
// (ecw/report/templates/tokens.css). Runs before every build; a Vitest test checks
// that the committed file matches tokens.json.
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const here = (p) => fileURLToPath(new URL(p, import.meta.url));
const tokens = JSON.parse(readFileSync(here("../src/theme/tokens.json"), "utf8"));
const kebab = (s) => s.replace(/[A-Z]/g, (m) => `-${m.toLowerCase()}`);

function cssForTheme(name) {
  const vars = Object.entries(tokens.themes[name]).map(([k, v]) => `  --${kebab(k)}: ${v};`);
  vars.push(`  --font-family: "${tokens.font.family}", ${tokens.font.fallback};`);
  vars.push(`  --table-numeric: ${tokens.font.tableNumeric};`);
  return vars.join("\n");
}

const css =
  "/* Generated from tokens.json by scripts/export-tokens.mjs. Do not edit. */\n" +
  ["light", "dark"].map((n) => `:root[data-theme="${n}"] {\n  color-scheme: ${n};\n${cssForTheme(n)}\n}`).join("\n") +
  "\n";
writeFileSync(here("../src/theme/tokens.css"), css);
writeFileSync(here("../../ecw/report/templates/tokens.css"), css);
console.log("tokens.css written");
