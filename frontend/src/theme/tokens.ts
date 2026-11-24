/** Design tokens (spec §10.3). The JSON file is the single source: the app applies it as
 * CSS custom properties and the report build exports the same values (tokens.css). */
import tokens from "./tokens.json";

export type ThemeName = "light" | "dark";
export const THEMES: ThemeName[] = ["light", "dark"];
export type TokenName = keyof (typeof tokens)["themes"]["light"];

const kebab = (s: string) => s.replace(/[A-Z]/g, (m) => `-${m.toLowerCase()}`);

export function cssForTheme(name: ThemeName): string {
  const t = tokens.themes[name];
  const vars = Object.entries(t).map(([k, v]) => `  --${kebab(k)}: ${v};`);
  vars.push(`  --font-family: "${tokens.font.family}", ${tokens.font.fallback};`);
  vars.push(`  --table-numeric: ${tokens.font.tableNumeric};`);
  return vars.join("\n");
}

export function themeCss(): string {
  return THEMES.map((n) => `:root[data-theme="${n}"] {\n  color-scheme: ${n};\n${cssForTheme(n)}\n}`).join("\n");
}

export function color(name: TokenName, theme: ThemeName = "light"): string {
  return tokens.themes[theme][name];
}
