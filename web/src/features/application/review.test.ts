import { describe, expect, it } from "vitest";
import {
  canSendRevision, decisionRows, notesLine, notesRows, screenFor, pageUrl, reviewState, reviseBody, versionsRows, warningLine, type SummaryView,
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
