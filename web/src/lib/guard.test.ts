/// <reference types="vite/client" />
import { describe, expect, it } from "vitest";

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
