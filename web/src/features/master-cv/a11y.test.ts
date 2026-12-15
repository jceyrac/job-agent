// Accessibility audit of the Master CV screens (spec 052, T030 / SC-005), run as unit
// tests: WCAG AA contrast of the colour pairs these screens use in light and dark,
// touch-target size, and that every form control has an accessible name. A live
// browser audit (axe/Lighthouse) is not available in this repo's toolchain.
/// <reference types="vite/client" />
import { describe, expect, it } from "vitest";

const styles = import.meta.glob("../../styles/*.css", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
const css = styles["../../styles/tokens.css"];
const app = styles["../../styles/app.css"];
const sources = import.meta.glob("./*.tsx", { query: "?raw", import: "default", eager: true }) as Record<string, string>;

function vars(block: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const m of block.matchAll(/--([a-z0-9-]+):\s*(#[0-9A-Fa-f]{6})/g)) out[m[1]] = m[2];
  return out;
}
const lightBlock = css.slice(css.indexOf(":root {"), css.indexOf("@media (prefers-color-scheme: dark)"));
const darkBlock = css.slice(css.indexOf(':root[data-theme="dark"]'));
const light = vars(lightBlock);
const dark = { ...light, ...vars(darkBlock) };

function lum(hex: string): number {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
}
function ratio(a: string, b: string): number {
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}

// [foreground token, background token] pairs used by the Master CV screens.
const PAIRS: [string, string][] = [
  ["text", "surface"], ["text-2", "surface"], ["text-3", "surface"], ["text", "bg"],
  ["text-3", "bg"], ["text-2", "bg"], ["accent-fg", "bg"], ["accent-fg", "surface"],
  ["accent-text", "accent-soft"], ["text-2", "surface-2"],
  ["status-rejected-fg", "surface"], ["status-rejected-fg", "bg"], ["accent-on", "accent"],
];

describe("contrast (WCAG AA, 4.5:1)", () => {
  for (const [name, theme] of [["light", light], ["dark", dark]] as const) {
    for (const [fg, bg] of PAIRS) {
      it(`${name}: ${fg} on ${bg}`, () => {
        expect(theme[fg], `token ${fg}`).toBeTruthy();
        expect(theme[bg], `token ${bg}`).toBeTruthy();
        expect(ratio(theme[fg], theme[bg])).toBeGreaterThanOrEqual(4.5);
      });
    }
  }
});

describe("touch targets and focus", () => {
  it("summary rows are at least 44 px tall", () => {
    const m = /\.mrow \{[^}]*min-height:\s*(\d+)px/.exec(app);
    expect(Number(m?.[1])).toBeGreaterThanOrEqual(44);
  });
  it("editor buttons and inputs use the 44 px hit size", () => {
    expect(app).toMatch(/\.master button, \.master input[^{]*\{ min-height: var\(--hit\)/);
    expect(css).toMatch(/--hit:\s*44px/);
  });
  it("keyboard focus is visible globally", () => {
    expect(app).toMatch(/:focus-visible\s*\{/);
  });
});

describe("accessible names", () => {
  const files = Object.keys(sources);
  it("covers the screens", () => expect(files.length).toBeGreaterThanOrEqual(6));
  for (const f of files) {
    const src = sources[f];
    it(`${f}: every input, textarea and select is labelled`, () => {
      const re = /<(input|textarea|select)\b[^>]*>/g;
      for (const m of src.matchAll(re)) {
        const tag = m[0];
        const before = src.slice(Math.max(0, m.index! - 260), m.index!);
        const wrapped = before.lastIndexOf("<label") > before.lastIndexOf("</label>");
        const id = /\bid="([^"]+)"/.exec(tag)?.[1];
        const byFor = (id && src.includes(`htmlFor="${id}"`)) || (tag.includes("{...common}") && src.includes("htmlFor={id}"));
        expect(/aria-label=/.test(tag) || wrapped || !!byFor, `${f}: ${tag.slice(0, 60)}`).toBe(true);
      }
    });
    it(`${f}: no click handler on a non-interactive element`, () => {
      expect(/<(div|span|li|p)\b[^>]*onClick=/.test(src)).toBe(false);
    });
  }
});
