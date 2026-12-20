// Batch status update: request body, validation and result text (spec 058, boards S058-Update-*). Pure.
import { ymd } from "./trackingFilterModel";

export type Outcome = "interviewing" | "offer" | "rejected" | "no_reply" | "withdrawn" | "no_change";

export const OUTCOMES: { value: Outcome; label: string; hint: string }[] = [
  { value: "interviewing", label: "Interviewing", hint: "They invited you to interview" },
  { value: "offer", label: "Offer", hint: "You received an offer" },
  { value: "rejected", label: "Rejected", hint: "They said no" },
  { value: "no_reply", label: "No reply", hint: "Closes it as rejected, reason “no reply”" },
  { value: "withdrawn", label: "Withdrawn", hint: "You withdrew" },
  { value: "no_change", label: "No change", hint: "Checked, no news. Nothing else changes" },
];

export interface BatchBody {
  outcome: Outcome;
  occurred_at: string;
  notes?: string;
  items: { job_id: string; occurred_at?: string }[];
}

export interface BatchResult { job_id: string; result: "updated" | "skipped"; reason?: string | null; new_status?: string | null }

export interface BatchResponse {
  batch_id: string;
  outcome: Outcome;
  results: BatchResult[];
  updated: number;
  skipped: number;
  undo_until: string;
}

export interface UndoResponse { batch_id: string; restored: number; skipped: { job_id: string; reason: string }[] }

const ISO = /^\d{4}-\d{2}-\d{2}$/;

function dateError(value: string, today: Date, what: string): string | null {
  if (!ISO.test(value) || Number.isNaN(Date.parse(value))) return `${what} is not a valid date.`;
  if (value > ymd(today)) return `${what} is in the future.`;
  return null;
}

export function buildBatchRequest(
  input: { outcome: Outcome; date: string; notes: string; selected: string[]; overrides: Record<string, string> },
  today: Date,
): { ok: true; body: BatchBody } | { ok: false; error: string } {
  if (!input.date) return { ok: false, error: "Pick the date for all." };
  const e = dateError(input.date, today, "The date for all");
  if (e) return { ok: false, error: e };
  if (input.selected.length < 1) return { ok: false, error: "Select at least one application." };
  if (input.selected.length > 100) return { ok: false, error: "Update at most 100 applications at once." };
  const items: BatchBody["items"] = [];
  for (const id of input.selected) {
    const o = input.overrides[id];
    if (o) {
      const oe = dateError(o, today, "A row date");
      if (oe) return { ok: false, error: oe };
      items.push({ job_id: id, occurred_at: o });
    } else {
      items.push({ job_id: id });
    }
  }
  const body: BatchBody = { outcome: input.outcome, occurred_at: input.date, items };
  const notes = input.notes.trim();
  if (notes) body.notes = notes;
  return { ok: true, body };
}

export function doneSummary(r: BatchResponse): string {
  if (r.updated === 0) return `Nothing updated · ${r.skipped} skipped`;
  return r.skipped ? `${r.updated} updated · ${r.skipped} skipped` : `${r.updated} updated`;
}

// The server sends plain words; anything that looks like a code is replaced rather than shown.
export function skipText(reason: string | null | undefined): string {
  if (!reason || /^[a-z0-9_]+$/.test(reason)) return "could not be updated";
  return reason;
}

export function canUndo(r: BatchResponse, now: number = Date.now()): boolean {
  const until = Date.parse(r.undo_until);
  return r.updated > 0 && !Number.isNaN(until) && now < until;
}

export function undoSummary(u: UndoResponse): string {
  if (!u.skipped.length) return `${u.restored} restored`;
  return `${u.restored} restored · ${u.skipped.length} left as it is (changed since the update)`;
}
