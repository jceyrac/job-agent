import { describe, expect, it } from "vitest";
import { WHAT, SHEET_CHOICES, availability, buildEventBody, buildPatchBody, needsApplied, suggestedRound, type EventDraft } from "./eventDraftModel";

const TODAY = new Date(2026, 11, 20);
const draft = (over: Partial<EventDraft> = {}): EventDraft => ({
  what: "applied", date: "2026-10-01", appliedDate: "", notes: "", interviewType: null, round: null, ...over,
});

describe("event draft (spec 058, S058-Event-Sheet)", () => {
  it("offers what happened in the board's words and order", () => {
    expect(SHEET_CHOICES.map((w) => w.label)).toEqual([
      "Applied", "Interview invite", "Interview", "Offer", "Rejected", "No reply", "Withdrawn",
    ]);
    expect(WHAT.some((w) => w.key === "checked")).toBe(true);              // still buildable, not a sheet chip
  });

  it("maps each choice to an event and the status it implies", () => {
    expect(buildEventBody(draft(), "applied", TODAY)).toMatchObject({ ok: true, body: { event: "application_submitted", new_status: "applied" } });
    expect(buildEventBody(draft({ what: "invited" }), "applied", TODAY)).toMatchObject({ body: { event: "interview_invited", new_status: "interviewing" } });
    expect(buildEventBody(draft({ what: "offer" }), "interviewing", TODAY)).toMatchObject({ body: { event: "decision_received", outcome: "positive", new_status: "offer" } });
    expect(buildEventBody(draft({ what: "rejected" }), "applied", TODAY)).toMatchObject({ body: { event: "decision_received", outcome: "negative", new_status: "rejected" } });
    expect(buildEventBody(draft({ what: "withdrew" }), "applied", TODAY)).toMatchObject({ body: { event: "withdrawn", new_status: "withdrawn" } });
  });

  it("No reply is a rejection with the reason 'No reply', keeping the user's notes", () => {
    expect(buildEventBody(draft({ what: "no_reply" }), "applied", TODAY)).toMatchObject({
      body: { event: "decision_received", outcome: "negative", new_status: "rejected", notes: "No reply" } });
    expect(buildEventBody(draft({ what: "no_reply", notes: " chased twice " }), "applied", TODAY)).toMatchObject({
      body: { notes: "No reply: chased twice" } });
  });

  it("keeps the current status when the event is back-dated behind it", () => {
    expect(buildEventBody(draft({ what: "invited" }), "offer", TODAY)).toMatchObject({ body: { new_status: "offer" } });
    expect(buildEventBody(draft({ what: "applied" }), "interviewing", TODAY)).toMatchObject({ body: { new_status: "interviewing" } });
    expect(buildEventBody(draft({ what: "invited" }), "rejected", TODAY)).toMatchObject({ body: { new_status: "rejected" } });
    expect(buildEventBody(draft({ what: "offer" }), "applied", TODAY)).toMatchObject({ body: { new_status: "offer" } });
  });

  it("a checked mark never changes the status", () => {
    expect(buildEventBody(draft({ what: "checked" }), "interviewing", TODAY)).toMatchObject({ body: { event: "checked", new_status: "interviewing" } });
  });

  it("requires a date and never fills it in", () => {
    expect(buildEventBody(draft({ date: "" }), "applied", TODAY)).toEqual({ ok: false, error: "Pick the date." });
  });

  it("refuses a future or malformed date", () => {
    expect(buildEventBody(draft({ date: "2026-12-21" }), "applied", TODAY).ok).toBe(false);
    expect(buildEventBody(draft({ date: "yesterday" }), "applied", TODAY).ok).toBe(false);
  });

  it("an interview needs a type and a round of at least 1", () => {
    const iv = draft({ what: "interview", date: "2026-11-10" });
    expect(buildEventBody(iv, "applied", TODAY)).toEqual({ ok: false, error: "Pick the interview type." });
    expect(buildEventBody({ ...iv, interviewType: "video" }, "applied", TODAY)).toEqual({ ok: false, error: "Enter the round (1 or more)." });
    expect(buildEventBody({ ...iv, interviewType: "video", round: 0 }, "applied", TODAY).ok).toBe(false);
    expect(buildEventBody({ ...iv, interviewType: "video", round: 2 }, "applied", TODAY)).toMatchObject({
      ok: true, body: { event: "interview", new_status: "interviewing", interview_type: "video", interview_round: 2 },
    });
  });

  it("only interviews carry type and round", () => {
    const r = buildEventBody(draft({ interviewType: "phone", round: 1 }), "new", TODAY);
    expect(r.ok && "interview_type" in r.body).toBe(false);
  });

  it("suggests the next round from the interviews already logged", () => {
    expect(suggestedRound([{ type: "interview" }, { type: "applied" }, { type: "interview" }])).toBe(3);
    expect(suggestedRound([])).toBe(1);
  });

  it("builds an edit patch with only what is set, validating the date", () => {
    expect(buildPatchBody({ date: "2026-10-02", notes: "n", interviewType: "onsite", round: 3 }, "interview", TODAY))
      .toEqual({ ok: true, body: { occurred_at: "2026-10-02", notes: "n", interview_type: "onsite", interview_round: 3 } });
    expect(buildPatchBody({ date: "2026-10-02", notes: "", interviewType: "onsite", round: 3 }, "application_submitted", TODAY))
      .toEqual({ ok: true, body: { occurred_at: "2026-10-02" } });
    expect(buildPatchBody({ date: "", notes: "", interviewType: null, round: null }, "interview", TODAY).ok).toBe(false);
  });
});

describe("a job that is not applied yet (PO staging feedback)", () => {
  it("asks 'When did you apply?' for every event but Applied, for new, queued and ready jobs", () => {
    for (const s of ["new", "queued", "ready", ""]) {
      expect(needsApplied("invited", s)).toBe(true);
      expect(needsApplied("interview", s)).toBe(true);
      expect(needsApplied("offer", s)).toBe(true);
      expect(needsApplied("no_reply", s)).toBe(true);
      expect(needsApplied("applied", s)).toBe(false);
    }
    for (const s of ["applied", "interviewing", "offer", "rejected"]) expect(needsApplied("invited", s)).toBe(false);
  });

  it("sends applied_at with the event, in one request", () => {
    const r = buildEventBody(draft({ what: "invited", date: "2026-11-20", appliedDate: "2026-11-12" }), "ready", TODAY);
    expect(r).toMatchObject({ ok: true, body: { event: "interview_invited", new_status: "interviewing", applied_at: "2026-11-12" } });
  });

  it("requires the applied date, no later than the event date and not in the future", () => {
    const base = draft({ what: "invited", date: "2026-11-20" });
    expect(buildEventBody(base, "ready", TODAY)).toEqual({ ok: false, error: "Pick when you applied." });
    expect(buildEventBody({ ...base, appliedDate: "2026-11-21" }, "ready", TODAY))
      .toEqual({ ok: false, error: "You can't have applied after the event date." });
    expect(buildEventBody({ ...base, appliedDate: "2026-11-20" }, "ready", TODAY).ok).toBe(true);
  });

  it("does not send applied_at when the choice is Applied or the job is already applied", () => {
    const a = buildEventBody(draft({ what: "applied", appliedDate: "2026-10-01" }), "ready", TODAY);
    expect(a.ok && "applied_at" in a.body).toBe(false);
    const b = buildEventBody(draft({ what: "invited", appliedDate: "2026-10-01" }), "applied", TODAY);
    expect(b.ok && "applied_at" in b.body).toBe(false);
  });
});

describe("choices reachable from the current status", () => {
  it("enables everything for open and not-yet-applied jobs", () => {
    for (const s of ["new", "queued", "ready", "applied", "interviewing", "offer"]) {
      for (const w of SHEET_CHOICES) expect(availability(w.key, s).enabled).toBe(true);
    }
  });

  it("lets a closed application take back-dated events", () => {
    for (const s of ["rejected", "withdrawn"]) expect(availability("invited", s).enabled).toBe(true);
  });

  it("disables every choice, with the reason, on an archived or expired job", () => {
    for (const s of ["archived", "expired"]) {
      const a = availability("invited", s);
      expect(a.enabled).toBe(false);
      expect(a.reason).toBe(`This job is ${s}, not an open application.`);
      expect(buildEventBody(draft({ what: "invited" }), s, TODAY)).toEqual({ ok: false, error: a.reason });
    }
  });
});
