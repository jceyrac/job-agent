// View model for preparing a CV in the app (spec 054, boards S054-Prepare / S054-Progress).
// Pure: the run comes from GET /jobs/{id}/preparation, nothing here talks to the server.
import type { components } from "../../lib/api-types";

export type RunView = Pick<components["schemas"]["Run"], "id" | "job_id" | "status" | "step" | "gate" | "error">;

export const STEPS = [
  { key: "started", label: "Started" },
  { key: "analysing", label: "Analysing" },
  { key: "writing", label: "Writing" },
  { key: "rendering", label: "Rendering" },
  { key: "approval", label: "Your approval" },
] as const;

export type StepState = "done" | "current" | "todo" | "failed";

export function stepList(run: RunView | null): { key: string; label: string; state: StepState }[] {
  if (!run) return STEPS.map((s) => ({ ...s, state: "todo" as StepState }));
  if (run.status === "ready") return STEPS.map((s) => ({ ...s, state: "done" as StepState }));
  const at = Math.max(0, STEPS.findIndex((s) => s.key === (run.step ?? "started")));
  const here: StepState = run.status === "failed" ? "failed" : "current";
  return STEPS.map((s, i) => ({ ...s, state: i < at ? "done" : i === at ? here : "todo" }));
}

export const POLL_MS = 3000;

// Poll only while the runner is working; a run waiting for the owner needs no polling.
export function pollInterval(run: RunView | null): number | null {
  return run && (run.status === "queued" || run.status === "running") ? POLL_MS : null;
}

export function canPrepare(me: { webActionsEnabled: boolean; cvPrepareEnabled: boolean }): boolean {
  return me.webActionsEnabled && me.cvPrepareEnabled;
}

export function needsYouLabel(status: string): string | null {
  if (status === "needs_you") return "Details missing";
  if (status === "awaiting_approval") return "CV to approve";
  return null;
}
