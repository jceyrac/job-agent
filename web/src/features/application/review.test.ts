import { createElement } from "react";
import { renderToString } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { PagesViewer } from "./PagesViewer";
import {
  canSendRevision, documentsModel, fileUrl, stepZoom, visiblePage, decisionRows, findingCards, findingsLine, notesLine, notesRows, screenFor, pageUrl, reviewState, reviseBody, versionsRows, warningLine, type SummaryView,
} from "./review";

const summary: SummaryView = {
  master_version: 2,
  roles: [
    { title: "Instructor", kept: false, bullets_kept: 0, bullets_total: 3 },
    { title: "Banking API PM", kept: true, bullets_kept: 2, bullets_total: 4 },
    { title: "Data PM", kept: true, bullets_kept: 3, bullets_total: 3 },
  ],
  competencies: [{ label: "Delivery", kept: false }, { label: "Payments", kept: true }],
  education: [],
  optional_added: ["Side project"],
  written: { title: "Senior PM | Payments", profile: "A profile." },
  contact_profile: "swiss",
  not_claimed: ["Card issuing"],
  fit: { recap: "r", angle: "payments APIs", gaps: ["Card issuing"] },
  revision_diff: [],
};

describe("Review view model (spec 054, boards S054-Review / S054-Changes / S054-Revise)", () => {
  it("shows no warning when nothing failed", () => {
    expect(warningLine({ lint_failed: [], critique_unresolved: false })).toBeNull();
  });

  it("words one failed check in plain language", () => {
    expect(warningLine({ lint_failed: ["pages"], critique_unresolved: false }))
      .toBe("1 check to look at: the CV is longer than two pages.");
  });

  it("counts several checks and the unresolved review, with a fallback for unknown ids", () => {
    expect(warningLine({ lint_failed: ["pages", "zzz"], critique_unresolved: true }))
      .toBe("3 checks to look at: the CV is longer than two pages; another check failed; the agent's own review still has doubts.");
  });

  it("allows Approve and Revise only while the run waits for approval", () => {
    expect(reviewState("awaiting_approval")).toEqual({ canApprove: true, canRevise: true, waiting: false });
    expect(reviewState("queued")).toEqual({ canApprove: false, canRevise: false, waiting: true });
    expect(reviewState("ready")).toEqual({ canApprove: false, canRevise: false, waiting: false });
  });

  it("builds one Decisions list with Agent and Rule chips", () => {
    const rows = decisionRows(summary);
    expect(rows).toEqual([
      { area: "Roles", text: "Left out Instructor", by: "Agent" },
      { area: "Roles", text: "Added Side project (optional)", by: "Agent" },
      { area: "Bullets", text: "Kept 2 of 4 bullets at Banking API PM", by: "Agent" },
      { area: "Competencies", text: "Left out Delivery", by: "Agent" },
      { area: "Title", text: "Senior PM | Payments", by: "Agent" },
      { area: "Profile", text: "Rewritten around payments APIs", by: "Agent" },
      { area: "Not claimed", text: "Card issuing: asked for, not in your master CV", by: "Agent" },
      { area: "Contact", text: "Swiss details", by: "Rule" },
    ]);
  });

  it("skips areas with nothing to say", () => {
    const rows = decisionRows({ ...summary, roles: [], competencies: [], optional_added: [], not_claimed: [],
      written: { title: null, profile: null }, contact_profile: null });
    expect(rows).toEqual([]);
  });

  it("requires at least one non-empty line to send a revision", () => {
    expect(canSendRevision("")).toBe(false);
    expect(canSendRevision(" \n  \n")).toBe(false);
    expect(canSendRevision("Shorten the profile.")).toBe(true);
    expect(canSendRevision("x".repeat(4001))).toBe(false);
  });

  it("builds the revise body from the non-empty lines", () => {
    expect(reviseBody(3, "  Shorten the profile.\n\n Move Powens up. "))
      .toEqual({ kind: "revise", gate_seq: 3, notes: "Shorten the profile.\nMove Powens up." });
  });

  it("builds page image URLs from ids only", () => {
    expect(pageUrl("job-1", 2, 1)).toBe("/api/v1/me/jobs/job-1/versions/2/pages/1");
  });

  const finding = (o: object = {}) => ({
    id: "unsupported_terms:kubernetes", check: "unsupported_terms", title: "A term is not backed by your master CV",
    term: "kubernetes", field: "profile", context: "Led payments APIs with Kubernetes at scale.", start: 23, end: 33,
    remove_note: 'Rewrite the profile without "kubernetes"', hint: "If it is true, add it to your master CV so the agent can use it next time.", ...o,
  });

  it("builds one card per finding with the term, its field and the highlighted context", () => {
    const [c] = findingCards({ findings: [finding()], acknowledged: [] });
    expect(c.term).toBe("kubernetes");
    expect(c.where).toBe("in the profile");
    expect(c.parts).toEqual({ before: "Led payments APIs with ", mark: "Kubernetes", after: " at scale." });
    expect(c.removeNote).toBe('Rewrite the profile without "kubernetes"');
    expect(c.hint).toContain("master CV");
  });

  it("names each field in plain words and tolerates a missing context", () => {
    const where = (field: string | null) => findingCards({ findings: [finding({ field, context: null, start: null, end: null })] })[0];
    expect(where("title").where).toBe("in the title");
    expect(where("competency").where).toBe("in a competency");
    expect(where("bullet").where).toBe("in a bullet");
    expect(where(null).where).toBeNull();
    expect(where("title").parts).toBeNull();
  });

  it("offers Remove only when there is a note to send, and always Keep", () => {
    const cards = findingCards({ findings: [finding(), finding({ id: "interests_present", check: "interests_present", remove_note: null })] });
    expect(cards.map((c) => c.removeNote !== null)).toEqual([true, false]);
  });

  it("clears the findings the owner kept", () => {
    const s = { findings: [finding(), finding({ id: "em_dash:x", check: "em_dash", term: "\u2014" })], acknowledged: ["em_dash:x"] };
    expect(findingCards(s).map((c) => c.id)).toEqual(["unsupported_terms:kubernetes"]);
    expect(findingsLine(s)).toBe("1 finding to look at. See What changed.");
    expect(findingsLine({ findings: [finding()], acknowledged: ["unsupported_terms:kubernetes"] })).toBeNull();
    expect(findingsLine({})).toBeNull();
  });

  it("never lets a warning block Approve", () => {
    expect(reviewState("awaiting_approval").canApprove).toBe(true);     // independent of findings, lint and critique
  });

  it("lists every note with who raised it and a plain status", () => {
    const rows = notesRows({
      notes: [
        { text: "Delete the Beta experience", by: "you", status: "applied", reason: "" },
        { text: "Delete the PM experience", by: "you", status: "ambiguous", reason: "More than one item matches.", candidates: ["A PM", "B PM"] },
        { text: "Shorten the profile to one line", by: "you", status: "not_applied", reason: "The profile is 250 characters, over the limit of 100." },
        { text: "sound confident", by: "you", status: "not_checked", reason: "" },
        { text: 'remove "synergy"', by: "reviewer", status: "not_applied", reason: "" },
      ],
    });
    expect(rows.map((r) => [r.by, r.label])).toEqual([
      ["You", "Applied"], ["You", "Which one?"], ["You", "Not applied"], ["You", "Sent to the writer, not checked"], ["Reviewer", "Not applied"],
    ]);
    expect(rows[1].detail).toBe("A PM, B PM");
    expect(rows[2].detail).toContain("250 characters");
    expect(rows.map((r) => r.ok)).toEqual([true, false, false, false, false]);
  });

  it("counts the notes that need a look, and says nothing when all went well", () => {
    expect(notesLine({ notes: [] })).toBeNull();
    expect(notesLine({ notes: [{ text: "a", by: "you", status: "applied", reason: "" }] })).toBeNull();
    expect(notesLine({ notes: [
      { text: "a", by: "you", status: "applied", reason: "" },
      { text: "b", by: "you", status: "not_found", reason: "" },
      { text: "c", by: "you", status: "ambiguous", reason: "" },
    ] })).toBe("2 of 3 notes not applied. See What changed.");
  });

  it("sends the owner to the timeline while the agent works and back to the review when a version waits", () => {
    for (const s of ["queued", "running", "needs_you", "failed", "stopped"]) expect(screenFor(s)).toBe("prepare");
    for (const s of ["awaiting_approval", "ready"]) expect(screenFor(s)).toBe("review");
    expect(screenFor(undefined)).toBeNull();
  });

  it("lists versions newest first with the trigger and the approved flag", () => {
    const rows = versionsRows([
      { version: 1, trigger: "first", notes: null, approved: false, created_at: "2026-12-16T09:00:00Z", master_version: 2 },
      { version: 2, trigger: "revision", notes: "Shorten", approved: true, created_at: "2026-12-16T10:00:00Z", master_version: 2 },
    ]);
    expect(rows.map((r) => r.version)).toEqual([2, 1]);
    expect(rows[0]).toMatchObject({ label: "Revision: Shorten", approved: true });
    expect(rows[1]).toMatchObject({ label: "First version", approved: false });
  });
});

describe("full-screen viewer (two-page CV)", () => {
  it("indicates the page most in view", () => {
    expect(visiblePage([1, 0])).toBe(1);
    expect(visiblePage([0.2, 0.8])).toBe(2);
    expect(visiblePage([0, 0])).toBe(1);
  });
  it("steps the zoom within its bounds", () => {
    expect(stepZoom(1, -1)).toBe(1);
    expect(stepZoom(1, 1)).toBe(1.5);
    expect(stepZoom(3, 1)).toBe(3);
  });
  it("renders every page of a 2-page version, starting on the requested one", () => {
    const html = renderToString(createElement(PagesViewer, { pages: [1, 2], urlOf: (p: number) => `/p/${p}`, startAt: 2, onClose: () => {} }));
    expect(html).toContain("CV page 1 of 2");
    expect(html).toContain("CV page 2 of 2");
    expect(html).toContain("Page 2 of 2");
  });
});


describe("Ready and Versions (T052, T055)", () => {
  it("approved: the approved version's documents and Mark as applied", () => {
    const d = documentsModel("ready", 2, 3);
    expect(d).toMatchObject({ show: true, approved: true, version: 2, heading: "Documents", markApplied: true });
    expect(d.downloads.map((x) => x.label)).toEqual(["CV · PDF", "CV · Word"]);
  });
  it("waiting for approval: the latest version's files, marked Not approved yet, no Mark as applied", () => {
    expect(documentsModel("awaiting_approval", null, 3)).toMatchObject({
      show: true, approved: false, version: 3, heading: "Documents · Not approved yet", markApplied: false,
    });
  });
  it("nothing to download without a version", () => {
    expect(documentsModel("running", null, null).show).toBe(false);
  });
  it("builds the download URL from ids the server gave, encoding the job id", () => {
    expect(fileUrl("a b", 2, "pdf")).toBe("/api/v1/me/jobs/a%20b/versions/2/file/pdf");
  });
  it("a version row carries its date, trigger, master and identity versions, page count and approved flag", () => {
    const [row] = versionsRows([
      { version: 2, trigger: "revision", notes: "Shorten", approved: true, created_at: "2026-12-16T10:00:00Z", master_version: 3, identity_version: 1, page_count: 2 },
    ]);
    expect(row).toMatchObject({ date: "2026-12-16", approved: true, identity_version: 1, page_count: 2 });
    expect(row.detail).toBe("Master v3 · Identity v1 · 2 pages");
  });
  it("at most one version is shown as approved", () => {
    const rows = versionsRows([
      { version: 1, trigger: "first", approved: true, created_at: "2026-12-16T09:00:00Z" },
      { version: 2, trigger: "revision", approved: false, created_at: "2026-12-16T10:00:00Z" },
    ]);
    expect(rows.filter((r) => r.approved)).toHaveLength(1);
  });
});
