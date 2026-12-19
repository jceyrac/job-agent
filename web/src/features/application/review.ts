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
  notes?: NoteIn[];
  findings?: FindingIn[];
  acknowledged?: string[];
}

export interface FindingIn {
  id: string; check: string; title: string; term: string | null; field: string | null;
  context: string | null; start: number | null; end: number | null; remove_note: string | null; hint: string | null;
}

export interface NoteIn {
  text: string; by: "you" | "reviewer"; status: string; reason: string; candidates?: string[];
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

const WHERE: Record<string, string> = {
  title: "in the title", profile: "in the profile", competency: "in a competency", bullet: "in a bullet",
};

// One card per finding the owner has not kept: the exact term, where it sits, the text with the term marked.
export function findingCards(s: SummaryView) {
  const kept = new Set(s.acknowledged ?? []);
  return (s.findings ?? []).filter((f) => !kept.has(f.id)).map((f) => ({
    id: f.id,
    title: f.title,
    term: f.term,
    where: f.field ? (WHERE[f.field] ?? null) : null,
    parts: f.context && f.start !== null && f.end !== null && f.end > f.start
      ? { before: f.context.slice(0, f.start), mark: f.context.slice(f.start, f.end), after: f.context.slice(f.end) }
      : null,
    removeNote: f.remove_note,
    hint: f.hint,
  }));
}

export function findingsLine(s: SummaryView): string | null {
  const n = findingCards(s).length;
  return n ? `${n} finding${n === 1 ? "" : "s"} to look at. See What changed.` : null;
}

const NOTE_LABEL: Record<string, string> = {
  applied: "Applied", not_applied: "Not applied", ambiguous: "Which one?", not_found: "Not found",
  not_understood: "Not understood", not_checked: "Sent to the writer, not checked",
};

// Every note, the owner's and the reviewer's, with its status (nothing is silently ignored).
export function notesRows(s: SummaryView) {
  return (s.notes ?? []).map((n) => ({
    text: n.text,
    by: n.by === "you" ? "You" : "Reviewer",
    label: NOTE_LABEL[n.status] ?? "Not applied",
    detail: n.candidates?.length ? n.candidates.join(", ") : n.reason,
    ok: n.status === "applied",
  }));
}

export function notesLine(s: SummaryView): string | null {
  const notes = s.notes ?? [];
  const bad = notes.filter((n) => n.status !== "applied" && n.status !== "not_checked").length;
  if (!bad) return null;
  return `${bad} of ${notes.length} note${notes.length === 1 ? "" : "s"} not applied. See What changed.`;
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
  created_at: string; master_version?: number | null; identity_version?: number | null; page_count?: number;
}

export function versionsRows(vs: VersionRowIn[]) {
  return [...vs].sort((a, b) => b.version - a.version).map((v) => ({
    version: v.version,
    label: v.trigger === "revision" ? `Revision: ${v.notes ?? ""}`.trim() : "First version",
    approved: v.approved,
    created_at: v.created_at,
    date: v.created_at.slice(0, 10),
    master_version: v.master_version ?? null,
    identity_version: v.identity_version ?? null,
    page_count: v.page_count ?? 0,
    detail: [
      v.master_version != null ? `Master v${v.master_version}` : null,
      v.identity_version != null ? `Identity v${v.identity_version}` : null,
      v.page_count ? `${v.page_count} page${v.page_count === 1 ? "" : "s"}` : null,
    ].filter(Boolean).join(" · "),
  }));
}

export function fileUrl(jobId: string, version: number, kind: "pdf" | "docx"): string {
  return `/api/v1/me/jobs/${encodeURIComponent(jobId)}/versions/${version}/file/${kind}`;
}

// The Documents card (board S054-Ready): the approved version's files and Mark as applied; while the CV waits
// for approval the latest version's files are offered, plainly marked as not approved yet.
export function documentsModel(runStatus: string, approvedVersion: number | null, latestVersion: number | null) {
  const approved = runStatus === "ready" && approvedVersion != null;
  const version = approved ? approvedVersion : latestVersion;
  return {
    show: version != null,
    approved,
    version,
    heading: approved ? "Documents" : "Documents · Not approved yet",
    markApplied: approved,
    downloads: [{ kind: "pdf" as const, label: "CV · PDF" }, { kind: "docx" as const, label: "CV · Word" }],
  };
}

// Full-screen CV viewer. The page shown in the indicator is the one most in view.
export function visiblePage(ratios: number[]): number {
  let best = 0;
  ratios.forEach((r, i) => { if (r > ratios[best]) best = i; });
  return best + 1;
}

export const ZOOMS = [1, 1.5, 2, 3];
export function stepZoom(zoom: number, dir: 1 | -1): number {
  const i = Math.max(0, ZOOMS.indexOf(zoom));
  return ZOOMS[Math.min(ZOOMS.length - 1, Math.max(0, i + dir))];
}
