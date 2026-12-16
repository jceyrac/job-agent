// View model for reviewing a rendered CV (spec 054; boards S054-Review, S054-Changes, S054-Revise).
// Pure: the data comes from GET /jobs/{id}/preparation and /versions/{n}.

export interface SummaryView {
  master_version?: number | null;
  roles?: { title?: string | null; kept: boolean; bullets_kept: number; bullets_total: number }[];
  competencies?: { label?: string | null; kept: boolean }[];
  education?: { title?: string | null; kept: boolean }[];
  optional_added?: (string | null)[];
  written?: { title?: string | null; profile?: string | null };
  contact_profile?: string | null;
  not_claimed?: string[];
  fit?: { recap?: string | null; angle?: string | null; gaps?: string[] };
  revision_diff?: unknown[];
}

const CHECK_TEXT: Record<string, string> = {
  pages: "the CV is longer than two pages",
  em_dash: "a long dash slipped in",
  facts_numbers: "a number does not match your master CV",
  roles_match_master: "a role differs from your master CV",
  current_role_first: "the current role is not first",
  contact_consistency: "the contact details do not match",
  in_progress_courses: "a course in progress is not marked",
  banned_phrases: "a phrase to avoid is used",
  interests_present: "the interests line is missing",
  spaced_dash: "a spaced dash was used",
  unsupported_terms: "a term is not backed by your master CV",
  notes_applied: "one of your notes was not applied",
  verbatim_from_master: "a line differs from your master CV",
};

export function warningLine(v: { lint_failed: string[]; critique_unresolved: boolean }): string | null {
  const parts = v.lint_failed.map((id) => CHECK_TEXT[id] ?? "another check failed");
  if (v.critique_unresolved) parts.push("the agent's own review still has doubts");
  if (parts.length === 0) return null;
  return `${parts.length} check${parts.length === 1 ? "" : "s"} to look at: ${parts.join("; ")}.`;
}

// Where the owner belongs for a run status: the timeline while the agent works, the review once a
// version waits for approval. Used by both screens so a revision always goes round the timeline.
export function screenFor(status: string | undefined): "prepare" | "review" | null {
  if (status === "queued" || status === "running" || status === "needs_you" || status === "failed" || status === "stopped") return "prepare";
  if (status === "awaiting_approval" || status === "ready") return "review";
  return null;
}

export function reviewState(status: string) {
  return {
    canApprove: status === "awaiting_approval",
    canRevise: status === "awaiting_approval",
    waiting: status === "queued" || status === "running",
  };
}

export interface DecisionRow { area: string; text: string; by: "Agent" | "Rule" }

// One "Decisions" list (board S054-Changes): what the agent chose, and the one rule-based choice.
export function decisionRows(s: SummaryView): DecisionRow[] {
  const rows: DecisionRow[] = [];
  const agent = (area: string, text: string) => rows.push({ area, text, by: "Agent" });
  const out = (s.roles ?? []).filter((r) => !r.kept).map((r) => r.title).filter(Boolean);
  if (out.length) agent("Roles", `Left out ${out.join(", ")}`);
  for (const t of s.optional_added ?? []) if (t) agent("Roles", `Added ${t} (optional)`);
  for (const r of s.roles ?? []) {
    if (r.kept && r.bullets_kept < r.bullets_total) {
      agent("Bullets", `Kept ${r.bullets_kept} of ${r.bullets_total} bullets at ${r.title}`);
    }
  }
  const comp = (s.competencies ?? []).filter((c) => !c.kept).map((c) => c.label).filter(Boolean);
  if (comp.length) agent("Competencies", `Left out ${comp.join(", ")}`);
  if (s.written?.title) agent("Title", s.written.title);
  if (s.written?.profile) {
    agent("Profile", s.fit?.angle ? `Rewritten around ${s.fit.angle}` : "Rewritten for this job");
  }
  for (const g of s.not_claimed ?? []) agent("Not claimed", `${g}: asked for, not in your master CV`);
  if (s.contact_profile === "swiss" || s.contact_profile === "french") {
    rows.push({ area: "Contact", text: s.contact_profile === "swiss" ? "Swiss details" : "French details", by: "Rule" });
  }
  return rows;
}

const MAX_NOTES = 4000;

function lines(text: string): string[] {
  return text.split("\n").map((l) => l.trim()).filter(Boolean);
}

export function canSendRevision(text: string): boolean {
  const n = lines(text).join("\n");
  return n.length > 0 && n.length <= MAX_NOTES;
}

export function reviseBody(gateSeq: number, text: string) {
  return { kind: "revise", gate_seq: gateSeq, notes: lines(text).join("\n") };
}

export function pageUrl(jobId: string, version: number, page: number): string {
  return `/api/v1/me/jobs/${encodeURIComponent(jobId)}/versions/${version}/pages/${page}`;
}

export interface VersionRowIn {
  version: number; trigger: string; notes?: string | null; approved: boolean;
  created_at: string; master_version?: number | null;
}

export function versionsRows(vs: VersionRowIn[]) {
  return [...vs].sort((a, b) => b.version - a.version).map((v) => ({
    version: v.version,
    label: v.trigger === "revision" ? `Revision: ${v.notes ?? ""}`.trim() : "First version",
    approved: v.approved,
    created_at: v.created_at,
    master_version: v.master_version ?? null,
  }));
}
