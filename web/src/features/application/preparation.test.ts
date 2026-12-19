import { describe, expect, it } from "vitest";
import css from "../../styles/app.css?raw";
import {
  SLOW_TEXT, elapsedLabel, isSlow, stepSeconds,
  STEPS,
  startedAgo,
  canPrepare,
  cardStatus,
  primaryAction,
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

describe("job page action (spec 054, staging feedback)", () => {
  const run = (status: string, step: string | null = null) =>
    ({ id: "r", job_id: "j", status, step, gate: null, error: null }) as never;

  it("offers Prepare CV (the sheet) when there is no live run", () => {
    for (const r of [null, run("stopped"), run("failed")]) {
      expect(primaryAction(r)).toEqual({ label: "Prepare CV", target: "sheet" });
    }
  });

  it("follows the run state", () => {
    expect(primaryAction(run("queued"))).toEqual({ label: "View preparation", target: "prepare" });
    expect(primaryAction(run("running", "writing"))).toEqual({ label: "View preparation", target: "prepare" });
    expect(primaryAction(run("needs_you"))).toEqual({ label: "Needs you", target: "prepare" });
    expect(primaryAction(run("awaiting_approval"))).toEqual({ label: "Review CV", target: "review" });
    expect(primaryAction(run("ready"))).toEqual({ label: "View CV", target: "review" });
  });

  it("describes the run as status text only, for the CV card", () => {
    expect(cardStatus(null)).toBe("Not prepared yet.");
    expect(cardStatus(run("queued"))).toBe("Waiting to start.");
    expect(cardStatus(run("running", "writing"))).toBe("Preparing: writing the CV.");
    expect(cardStatus(run("needs_you"))).toBe("Needs you: details are missing.");
    expect(cardStatus(run("awaiting_approval"))).toBe("The CV waits for your approval.");
    expect(cardStatus(run("ready"))).toBe("The CV is approved and ready.");
    expect(cardStatus(run("stopped"))).toBe("Preparation was stopped.");
    expect(cardStatus(run("failed"))).toBe("Preparation failed.");
  });
});

describe("step timing (staging feedback: spinner, elapsed time, slow notice)", () => {
  const at = (iso: string) => Date.parse(iso);
  const run = (step: string, updated_at: string): RunView =>
    ({ id: "r", job_id: "j", status: "running", step, gate: null, error: null, updated_at } as RunView);

  it("counts the elapsed seconds from the last step change", () => {
    expect(stepSeconds(run("writing", "2026-12-19T10:00:00Z"), at("2026-12-19T10:01:05Z"))).toBe(65);
    expect(stepSeconds(null)).toBeNull();
    expect(stepSeconds({ ...run("writing", "x") }, 0)).toBeNull();
  });

  it("formats seconds, minutes and hours", () => {
    expect(elapsedLabel(7)).toBe("7 s");
    expect(elapsedLabel(60)).toBe("1 min");
    expect(elapsedLabel(185)).toBe("3 min");
    expect(elapsedLabel(3700)).toBe("1 h 1 min");
  });

  it("flags a step past its usual duration, per step", () => {
    const start = "2026-12-19T10:00:00Z";
    expect(isSlow(run("writing", start), at("2026-12-19T10:01:59Z"))).toBe(false);
    expect(isSlow(run("writing", start), at("2026-12-19T10:02:01Z"))).toBe(true);
    expect(isSlow(run("analysing", start), at("2026-12-19T10:01:01Z"))).toBe(true);
    expect(isSlow(run("approval", start), at("2026-12-19T12:00:00Z"))).toBe(false);   // waiting for the owner is not slow
    expect(SLOW_TEXT).toBe("Taking longer than usual, still working");
  });

  it("stops the spinner animation under prefers-reduced-motion", () => {
    const block = css.slice(css.indexOf("@media (prefers-reduced-motion: reduce)"));
    expect(block).toContain(".steps__spinner");
    expect(block).toMatch(/animation:\s*none/);
    expect(css).toMatch(/\.steps__spinner\s*\{[^}]*animation:\s*steps-spin/);
  });
});
