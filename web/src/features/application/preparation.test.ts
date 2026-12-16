import { describe, expect, it } from "vitest";
import {
  STEPS,
  startedAgo,
  canPrepare,
  needsYouLabel,
  pollInterval,
  stepList,
  type RunView,
} from "./preparation";

const run = (over: Partial<RunView> = {}): RunView => ({
  id: "r1",
  job_id: "j1",
  status: "running",
  step: "analysing",
  gate: null,
  error: null,
  ...over,
});

describe("preparation view model (spec 054, boards S054-Progress)", () => {
  it("lists the five steps in order", () => {
    expect(STEPS.map((s) => s.label)).toEqual([
      "Started", "Analysing the job", "Writing the CV", "Rendering PDF", "Your approval",
    ]);
  });

  it("marks earlier steps done, the current one current, later ones todo", () => {
    const states = stepList(run({ step: "writing" })).map((s) => s.state);
    expect(states).toEqual(["done", "done", "current", "todo", "todo"]);
  });

  it("starts at the first step while the run is only queued", () => {
    expect(stepList(run({ status: "queued", step: null })).map((s) => s.state))
      .toEqual(["current", "todo", "todo", "todo", "todo"]);
  });

  it("waits on your approval at the last step", () => {
    const s = stepList(run({ status: "awaiting_approval", step: "approval", gate: { kind: "approval", seq: 1, fields: [] } }));
    expect(s.map((x) => x.state)).toEqual(["done", "done", "done", "done", "current"]);
  });

  it("is all done once the run is ready", () => {
    expect(stepList(run({ status: "ready", step: "approval" })).every((s) => s.state === "done")).toBe(true);
  });

  it("marks the step that failed", () => {
    const s = stepList(run({ status: "failed", step: "rendering", error: "x" }));
    expect(s.map((x) => x.state)).toEqual(["done", "done", "done", "failed", "todo"]);
  });

  it("shows no progress when there is no run", () => {
    expect(stepList(null).every((s) => s.state === "todo")).toBe(true);
  });

  it("polls every 3 s only while a run is queued or running", () => {
    expect(pollInterval(run({ status: "queued" }))).toBe(3000);
    expect(pollInterval(run({ status: "running" }))).toBe(3000);
    for (const status of ["needs_you", "awaiting_approval", "ready", "failed", "stopped"]) {
      expect(pollInterval(run({ status }))).toBeNull();
    }
    expect(pollInterval(null)).toBeNull();
  });

  it("offers Prepare only when both server flags are on", () => {
    expect(canPrepare({ webActionsEnabled: true, cvPrepareEnabled: true })).toBe(true);
    expect(canPrepare({ webActionsEnabled: true, cvPrepareEnabled: false })).toBe(false);
    expect(canPrepare({ webActionsEnabled: false, cvPrepareEnabled: true })).toBe(false);
  });

  it("says how long ago the run started", () => {
    const now = Date.parse("2026-12-16T10:10:00Z");
    expect(startedAgo("2026-12-16T10:09:30Z", now)).toBe("Started just now");
    expect(startedAgo("2026-12-16T10:09:00Z", now)).toBe("Started 1 min ago");
    expect(startedAgo("2026-12-16T08:00:00Z", now)).toBe("Started 2 h ago");
    expect(startedAgo("2026-12-14T10:00:00Z", now)).toBe("Started 2 d ago");
    expect(startedAgo("nope", now)).toBe("");
  });

  it("words the Needs you badge by what is needed", () => {
    expect(needsYouLabel("needs_you")).toBe("Details missing");
    expect(needsYouLabel("awaiting_approval")).toBe("CV to approve");
    expect(needsYouLabel("running")).toBeNull();
  });
});
