// X4 rules for every Master CV editor (spec 052 form-fix boards), checked on the stylesheet and sources.
/// <reference types="vite/client" />
import { describe, expect, it } from "vitest";

const css = Object.values(import.meta.glob("../../styles/app.css", { query: "?raw", import: "default", eager: true }) as Record<string, string>)[0];
const src = import.meta.glob("./*.tsx", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
const rule = (sel: string) => {
  const m = css.match(new RegExp(`(^|\\n)(?:\\.master )?${sel.replace(/[.[\]*]/g, "\\$&")}\\s*\\{([^}]*)\\}`));
  return m ? m[2] : "";
};

describe("field styling (light and dark through tokens)", () => {
  const f = rule(".mfield__control");
  it("44 px, bg inside the surface, border-strong, radius 8", () => {
    expect(f).toMatch(/min-height:\s*var\(--hit\)/);
    expect(f).toMatch(/background:\s*var\(--bg\)/);
    expect(f).toMatch(/border:\s*1px solid var\(--border-strong\)/);
    expect(f).toMatch(/border-radius:\s*8px/);
  });
  it("accent focus ring and a textarea that grows (no fixed height)", () => {
    expect(css).toMatch(/\.mfield__control:focus-visible\s*\{[^}]*focus-ring/);
    const ta = rule("textarea.mfield__control");
    expect(ta).toMatch(/resize:\s*none/);
    expect(ta).not.toMatch(/(^|[;\s])height:/);
  });
  it("label is 13px / 500 / text-2 with 6px to the field", () => {
    const l = rule(".mfield__label");
    expect(l).toMatch(/font-size:\s*13px/); expect(l).toMatch(/font-weight:\s*500/);
    expect(l).toMatch(/color:\s*var\(--text-2\)/); expect(l).toMatch(/margin-bottom:\s*6px/);
  });
  it("the editors share one field component, not raw inputs", () => {
    for (const p of ["./EditTextPage.tsx", "./EditRolePage.tsx", "./ItemSheet.tsx"]) {
      expect(src[p], p).toMatch(/<Field\b/);
      expect(src[p], p).not.toMatch(/<textarea\b(?![^>]*readOnly)[^>]*rows=/);
    }
  });
});

describe("item sheet", () => {
  it("is a modal dialog with Remove on the left and Done on the right", () => {
    const s = src["./ItemSheet.tsx"];
    expect(s).toMatch(/role="dialog"/); expect(s).toMatch(/aria-modal="true"/);
    expect(s.indexOf(">Remove<")).toBeGreaterThan(0);
    expect(s.indexOf(">Remove<")).toBeLessThan(s.indexOf(">Done<"));
  });
  it("is a bottom sheet on phones and a 440 px side panel on desktop", () => {
    expect(css).toMatch(/\.isheet\s*\{[^}]*border-radius:\s*16px 16px 0 0/);
    expect(css).toMatch(/@media \(min-width: 768px\)[\s\S]*\.isheet\s*\{[^}]*width:\s*440px/);
  });
  it("Remove is a danger text button, ↑ ↓ are 44 px icon buttons", () => {
    expect(rule(".isheet__remove")).toMatch(/color:\s*var\(--danger\)/);
    expect(rule(".mrow__move")).toMatch(/min-width:\s*var\(--hit\)/);
    expect(rule(".mrow__move")).toMatch(/min-height:\s*var\(--hit\)/);
  });
});
