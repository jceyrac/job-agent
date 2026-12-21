// The add / edit past-event sheet's draft and request bodies (spec 058, board S058-Event-Sheet). Pure.
import { ymd } from "../applications/trackingFilterModel";

export type WhatKey = "applied" | "invited" | "interview" | "offer" | "rejected" | "no_reply" | "withdrew" | "checked";
export type InterviewType = "phone" | "video" | "onsite";

export const INTERVIEW_TYPES: { value: InterviewType; label: string }[] = [
  { value: "phone", label: "Phone" },
  { value: "video", label: "Video" },
  { value: "onsite", label: "On-site" },
];

interface What { key: WhatKey; label: string; event: string; status: string | null; outcome?: "positive" | "negative"; sheet: boolean }

export const WHAT: What[] = [
  { key: "applied", label: "Applied", event: "application_submitted", status: "applied", sheet: true },
  { key: "invited", label: "Interview invite", event: "interview_invited", status: "interviewing", sheet: true },
  { key: "interview", label: "Interview", event: "interview", status: "interviewing", sheet: true },
  { key: "offer", label: "Offer", event: "decision_received", status: "offer", outcome: "positive", sheet: true },
  { key: "rejected", label: "Rejected", event: "decision_received", status: "rejected", outcome: "negative", sheet: true },
  { key: "no_reply", label: "No reply", event: "decision_received", status: "rejected", outcome: "negative", sheet: true },
  { key: "withdrew", label: "Withdrawn", event: "withdrawn", status: "withdrawn", sheet: true },
  // Not a chip on the board; still buildable (the timeline shows existing marks).
  { key: "checked", label: "Checked, no news", event: "checked", status: null, sheet: false },
];

// The chips of the board S058-Event-Sheet, in its order.
export const SHEET_CHOICES = WHAT.filter((w) => w.sheet);


export interface EventDraft {
  what: WhatKey;
  date: string;                     // required, never prefilled
  appliedDate: string;              // "When did you apply?", only for a job that is not applied yet
  notes: string;
  interviewType: InterviewType | null;
  round: number | null;
}

// How far along the application flow a status is; a back-dated event never moves a job backwards.
const RANK: Record<string, number> = { applied: 1, interviewing: 2, offer: 3, rejected: 4, withdrawn: 4 };

function statusAfter(natural: string, current: string): string {
  const cur = RANK[current];
  if (cur === undefined) return natural;            // not yet in the flow: the event starts it
  return (RANK[natural] ?? 0) > cur ? natural : current;
}

const ISO = /^\d{4}-\d{2}-\d{2}$/;

const NOT_APPLIED = ["", "new", "queued", "ready"];

// Every event but Applied itself needs an application date when the job is not applied yet.
export function needsApplied(what: WhatKey, status: string): boolean {
  return what !== "applied" && what !== "checked" && NOT_APPLIED.includes(status);
}

// Whether a choice can be recorded from the current status, and why not in plain words.
export function availability(_what: WhatKey, status: string): { enabled: boolean; reason?: string } {
  if (status === "archived" || status === "expired") {
    return { enabled: false, reason: `This job is ${status}, not an open application.` };
  }
  return { enabled: true };
}

function dateError(date: string, today: Date): string | null {
  if (!date) return "Pick the date.";
  if (!ISO.test(date) || Number.isNaN(Date.parse(date))) return "That date is not valid.";
  if (date > ymd(today)) return "The date is in the future.";
  return null;
}

export interface EventBody {
  event: string;
  occurred_at: string;
  applied_at?: string;
  new_status: string;
  outcome?: "positive" | "negative";
  notes?: string;
  interview_type?: InterviewType;
  interview_round?: number;
}

export function buildEventBody(
  d: EventDraft, currentStatus: string, today: Date,
): { ok: true; body: EventBody } | { ok: false; error: string } {
  const w = WHAT.find((x) => x.key === d.what)!;
  const av = availability(d.what, currentStatus);
  if (!av.enabled) return { ok: false, error: av.reason! };
  const de = dateError(d.date, today);
  if (de) return { ok: false, error: de };
  const askApplied = needsApplied(d.what, currentStatus);
  if (askApplied) {
    if (!d.appliedDate) return { ok: false, error: "Pick when you applied." };
    if (!ISO.test(d.appliedDate) || Number.isNaN(Date.parse(d.appliedDate))) return { ok: false, error: "That application date is not valid." };
    if (d.appliedDate > d.date) return { ok: false, error: "You can't have applied after the event date." };
  }
  if (d.what === "interview") {
    if (!d.interviewType) return { ok: false, error: "Pick the interview type." };
    if (d.round == null || !Number.isInteger(d.round) || d.round < 1) return { ok: false, error: "Enter the round (1 or more)." };
  }
  const body: EventBody = {
    event: w.event,
    occurred_at: d.date,
    new_status: w.status === null ? currentStatus : statusAfter(w.status, currentStatus),
  };
  if (w.outcome) body.outcome = w.outcome;
  if (askApplied) body.applied_at = d.appliedDate;
  const typed = d.notes.trim();
  const notes = d.what === "no_reply" ? (typed ? `No reply: ${typed}` : "No reply") : typed;
  if (notes) body.notes = notes;
  if (d.what === "interview") {
    body.interview_type = d.interviewType!;
    body.interview_round = d.round!;
  }
  return { ok: true, body };
}

export function buildPatchBody(
  d: Pick<EventDraft, "date" | "notes" | "interviewType" | "round">, eventType: string, today: Date,
): { ok: true; body: Record<string, unknown> } | { ok: false; error: string } {
  const de = dateError(d.date, today);
  if (de) return { ok: false, error: de };
  const body: Record<string, unknown> = { occurred_at: d.date };
  const notes = d.notes.trim();
  if (notes) body.notes = notes;
  if (eventType === "interview") {
    if (d.interviewType) body.interview_type = d.interviewType;
    if (d.round != null && Number.isInteger(d.round) && d.round >= 1) body.interview_round = d.round;
  }
  return { ok: true, body };
}

export function suggestedRound(events: { type: string }[]): number {
  return events.filter((e) => e.type === "interview").length + 1;
}
