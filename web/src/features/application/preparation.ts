// View model for preparing a CV in the app (spec 054, boards S054-Prepare / S054-Progress).
// Pure: the run comes from GET /jobs/{id}/preparation, nothing here talks to the server.
import type { components } from "../../lib/api-types";

export type RunView = Pick<components["schemas"]["Run"], "id" | "job_id" | "status" | "step" | "gate" | "error"> & {
  updated_at?: string;      // set when the step last changed: the step's elapsed time counts from it
};

export const STEPS = [
  { key: "started", label: "Started" },
  { key: "analysing", label: "Analysing the job" },
  { key: "writing", label: "Writing the CV" },
  { key: "rendering", label: "Rendering PDF" },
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

// "Started 1 min ago" (board S054-Progress). `now` is injectable for tests.
export function startedAgo(iso: string, now: number = Date.now()): string {
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return "";
  const min = Math.max(0, Math.floor((now - t) / 60_000));
  if (min < 1) return "Started just now";
  if (min < 60) return `Started ${min} min ago`;
  const h = Math.floor(min / 60);
  return h < 24 ? `Started ${h} h ago` : `Started ${Math.floor(h / 24)} d ago`;
}

// Seconds a step usually takes (measured on staging runs); past it the screen says so.
export const STEP_USUAL_S: Record<string, number> = { started: 20, analysing: 60, writing: 120, rendering: 60 };
export const SLOW_TEXT = "Taking longer than usual, still working";

export function stepSeconds(run: RunView | null, now: number = Date.now()): number | null {
  const t = run?.updated_at ? Date.parse(run.updated_at) : NaN;
  return Number.isNaN(t) ? null : Math.max(0, Math.floor((now - t) / 1000));
}

export function elapsedLabel(seconds: number): string {
  if (seconds < 60) return `${seconds} s`;
  const m = Math.floor(seconds / 60);
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
}

export function isSlow(run: RunView | null, now: number = Date.now()): boolean {
  const s = stepSeconds(run, now);
  const usual = run?.step ? STEP_USUAL_S[run.step] : undefined;
  return s != null && usual != null && s > usual;
}

export const CURRENT_STEP_HINT = "Usually 2–4 minutes in all";
export const LEAVE_NOTE =
  "You can leave this screen. The job shows Needs you in Applications when the CV is ready for your approval.";

// The job page's primary button follows the run (staging feedback): where it leads and what it says.
export function primaryAction(run: RunView | null): { label: string; target: "sheet" | "prepare" | "review" } {
  switch (run?.status) {
    case "queued":
    case "running": return { label: "View preparation", target: "prepare" };
    case "needs_you": return { label: "Needs you", target: "prepare" };
    case "awaiting_approval": return { label: "Review CV", target: "review" };
    case "ready": return { label: "View CV", target: "review" };
    default: return { label: "Prepare CV", target: "sheet" };      // none, stopped, failed
  }
}

// The "CV for this job" card shows the state only; the action is the button in the bar.
export function cardStatus(run: RunView | null): string {
  switch (run?.status) {
    case "queued": return "Waiting to start.";
    case "running": {
      const step = STEPS.find((s) => s.key === run.step)?.label;
      return step ? `Preparing: ${step.charAt(0).toLowerCase()}${step.slice(1)}.` : "Preparing.";
    }
    case "needs_you": return "Needs you: details are missing.";
    case "awaiting_approval": return "The CV waits for your approval.";
    case "ready": return "The CV is approved and ready.";
    case "stopped": return "Preparation was stopped.";
    case "failed": return "Preparation failed.";
    default: return "Not prepared yet.";
  }
}

export function needsYouLabel(status: string): string | null {
  if (status === "needs_you") return "Details missing";
  if (status === "awaiting_approval") return "CV to approve";
  return null;
}
