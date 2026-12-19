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

  it("the job page reads transitions from /next-statuses and the bar only renders what it is given", () => {
    // Spec 054: the page fetches the allowed moves once and shares them with the bar and the menu.
    expect(files["../features/feed/JobPage.tsx"]).toContain("nextStatuses");
    expect(files["../features/job/ActionBar.tsx"]).toContain("transitions: Transition[] | null");
    expect(files["../features/job/ActionBar.tsx"]).not.toContain("allowedFrom");
  });
});

describe("job page stays fresh after the CV is approved (staging feedback)", () => {
  it("re-reads next-statuses when the job's status changes and when the page becomes visible again", () => {
    const src = files["../features/feed/JobPage.tsx"];
    expect(src).toMatch(/statusVersion, job\?\.status\]/);
    expect(src).toContain("visibilitychange");
  });
  it("secondary buttons are never styled as disabled unless they are", () => {
    expect(files["../features/job/ActionBar.tsx"]).toContain("disabled={pending}");
    expect(files["../features/job/ActionBar.tsx"]).not.toMatch(/disabled=\{true\}/);
  });
});

describe("secondary action buttons look enabled (staging feedback: Applied looked greyed out)", () => {
  it("draw their outline with a token that has text-level contrast, not the hairline border", () => {
    expect(css).toMatch(/\.action-bar button \{ border-color: var\(--text-3\)/);
  });
});
