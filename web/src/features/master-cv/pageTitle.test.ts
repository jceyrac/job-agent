// Every Master CV screen puts its title in the shared page header (same title -> content gap as the Feed).
/// <reference types="vite/client" />
import { describe, expect, it } from "vitest";

const pages = import.meta.glob("./*Page.tsx", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
const css = Object.values(import.meta.glob("../../styles/app.css", { query: "?raw", import: "default", eager: true }) as Record<string, string>)[0];

describe("Master CV page titles", () => {
  it("the shared header gap is a spacing token", () => {
    expect(css).toMatch(/\.feed__header\s*\{\s*margin-bottom:\s*var\(--space-3\)/);
  });
  it("covers the overview, text, list, role editors and History", () => {
    expect(Object.keys(pages).sort()).toEqual([
      "./EditListPage.tsx", "./EditRolePage.tsx", "./EditTextPage.tsx", "./HistoryPage.tsx", "./MasterCvPage.tsx",
    ]);
  });
  for (const [name, src] of Object.entries(pages)) {
    it(`${name}: every <h1> sits inside <header className="feed__header">`, () => {
      const h1s = [...src.matchAll(/<h1\b/g)].map((m) => m.index!);
      expect(h1s.length).toBeGreaterThan(0);
      for (const at of h1s) {
        const open = src.lastIndexOf('<header className="feed__header">', at);
        const close = src.lastIndexOf("</header>", at);
        expect(open, `${name} h1 at ${at}`).toBeGreaterThan(close);
      }
    });
  }
});
