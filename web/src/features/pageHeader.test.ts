// Page headers share one gap between the title and the content below (design tokens).
// Reads the stylesheet and the page sources as text, so a page that skips the shared
// header wrapper (the Applications title sat on the chips) is caught.
/// <reference types="vite/client" />
import { describe, expect, it } from "vitest";

const styles = import.meta.glob("../styles/app.css", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
const pages = import.meta.glob("./*/*Page.tsx", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
const css = Object.values(styles)[0];

describe("page header spacing", () => {
  it("the shared header gap is a spacing token, not a raw value", () => {
    expect(css).toMatch(/\.feed__header\s*\{\s*margin-bottom:\s*var\(--space-3\)/);
  });
  for (const name of ["./feed/FeedPage.tsx", "./applications/ApplicationsPage.tsx"]) {
    it(`${name} puts its title in the shared header`, () => {
      const src = pages[name];
      expect(src, name).toBeTruthy();
      expect(src).toMatch(/<header className="feed__header">[\s\S]*?<h1 className="feed__title">[\s\S]*?<\/header>/);
    });
  }
  it("Applications: chips come after the header, not directly after the title", () => {
    const src = pages["./applications/ApplicationsPage.tsx"];
    expect(src.indexOf("</header>")).toBeLessThan(src.indexOf('role="tablist"'));
  });
});
