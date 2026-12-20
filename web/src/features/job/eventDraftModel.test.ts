import { describe, expect, it } from "vitest";
import { WHAT, buildEventBody, buildPatchBody, suggestedRound, type EventDraft } from "./eventDraftModel";

const TODAY = new Date(2026, 11, 20);
const draft = (over: Partial<EventDraft> = {}): EventDraft => ({
  what: "applied", date: "2026-10-01", notes: "", interviewType: null, round: null, ...over,
});

describe("event draft (spec 058, S058-Event-Sheet)", () => {
  it("offers what happened in the board's words", () => {
    expect(WHAT.map((w) => w.label)).toEqual([
      "Applied", "Invited to interview", "Interview", "Offer", "Rejected", "Withdrew", "Checked, no news",
    ]);
  });

  it("maps each choice to an event and the status it implies", () => {
    expect(buildEventBody(draft(), "new", TODAY)).toMatchObject({ ok: true, body: { event: "application_submitted", new_status: "applied" } });
    expect(buildEventBody(draft({ what: "invited" }), "applied", TODAY)).toMatchObject({ body: { event: "interview_invited", new_status: "interviewing" } });
    expect(buildEventBody(draft({ what: "offer" }), "interviewing", TODAY)).toMatchObject({ body: { event: "decision_received", outcome: "positive", new_status: "offer" } });
    expect(buildEventBody(draft({ what: "rejected" }), "applied", TODAY)).toMatchObject({ body: { event: "decision_received", outcome: "negative", new_status: "rejected" } });
    expect(buildEventBody(draft({ what: "withdrew" }), "applied", TODAY)).toMatchObject({ body: { event: "withdrawn", new_status: "withdrawn" } });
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
