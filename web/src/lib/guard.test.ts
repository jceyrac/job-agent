/// <reference types="vite/client" />
import { describe, expect, it } from "vitest";
import css from "../styles/app.css?raw";

// The transition graph lives in core/transitions.py. The frontend must read
// /next-statuses, never re-declare a status→edges map (Principle IV, T027).
const GRAPH = /"(new|queued|ready|applied|interviewing|offer|rejected|withdrawn|archived|expired)"\s*:\s*\[/;

const files = import.meta.glob("../**/*.{ts,tsx}", { as: "raw", eager: true });

describe("Principle IV guard (T027)", () => {
  it("web/ holds no hardcoded status-transition graph", () => {
    const violations = Object.entries(files)
      .filter(([p]) => !p.includes(".test.") && !p.includes("api-types"))
      .filter(([, content]) => GRAPH.test(content))
      .map(([p]) => p);
    expect(violations).toEqual([]);
  });

  it("ActionBar reads transitions from /next-statuses", () => {
    const src = files["../features/job/ActionBar.tsx"];
    expect(src).toContain("nextStatuses");
  });
});

describe("Appearance page styling (spec 055, FR-008, SC-004, E3)", () => {
  const block = css.slice(css.indexOf("/* appearance:start */"), css.indexOf("/* appearance:end */"));
  it("has its own marked block", () => {
    expect(block.length).toBeGreaterThan(50);
  });
  it("uses tokens only: no hex, rgb or hsl colour literal", () => {
    expect(block).not.toMatch(/#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(/);
  });
  it("rows are at least the 44 px target", () => {
    expect(block).toMatch(/\.appearance__row\s*\{[^}]*min-height:\s*64px/);          // the approved board's row; 64 >= 44
    expect(block).toMatch(/\.appearance__row\s*\{[^}]*min-width:\s*var\(--hit\)/);
  });
  it("draws the focus ring on the row and keeps the radio focusable", () => {
    expect(block).toMatch(/\.appearance__row:has\(\.appearance__input:focus-visible\)\s*\{[^}]*outline:/);
    expect(block).not.toMatch(/display:\s*none|visibility:\s*hidden/);
  });
});

