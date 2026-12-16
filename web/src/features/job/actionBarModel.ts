// Which buttons the job-page action bar shows (spec 054, staging feedback). Pure.
// With the CV agent the primary button is the prepare action; Applied and Archive follow; "To prepare"
// moves to the top-bar menu as "Save for later" (it still only sets the status, never starts the agent).
import type { Transition } from "../../lib/api";

export function barModel(transitions: Transition[], hasPrepare: boolean) {
  const queued = transitions.find((t) => !t.requires_reason && !t.requires_date && t.status === "queued") ?? null;
  const archive = transitions.find((t) => t.requires_reason) ?? null;
  const dated = transitions.filter((t) => t.requires_date);
  const plain = transitions.filter((t) => !t.requires_reason && !t.requires_date && t !== queued);
  return {
    primary: hasPrepare ? ("prepare" as const) : queued ? ("queued" as const) : null,
    queued,
    secondary: [...dated, ...(archive ? [archive] : []), ...plain],
    saveForLater: hasPrepare && queued ? { ...queued, label: "Save for later" } : null,
  };
}
