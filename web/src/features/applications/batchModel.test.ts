import { describe, expect, it } from "vitest";
import {
  OUTCOMES, buildBatchRequest, canUndo, doneSummary, skipText, undoSummary, type BatchResponse,
} from "./batchModel";

const TODAY = new Date(2026, 11, 20);
const base = { outcome: "no_reply" as const, date: "2026-11-30", notes: "", selected: ["a", "b", "c"], overrides: {} };

describe("batch request (spec 058, S058-Update-Sheet)", () => {
  it("lists the six outcomes in the board's order with plain labels", () => {
    expect(OUTCOMES.map((o) => o.label)).toEqual(["Interviewing", "Offer", "Rejected", "No reply", "Withdrawn", "No change"]);
  });

  it("builds the body from the selection, the one date and the overrides", () => {
    const r = buildBatchRequest({ ...base, overrides: { b: "2026-11-15" }, notes: " chased " }, TODAY);
    expect(r).toEqual({
      ok: true,
      body: {
        outcome: "no_reply", occurred_at: "2026-11-30", notes: "chased",
        items: [{ job_id: "a" }, { job_id: "b", occurred_at: "2026-11-15" }, { job_id: "c" }],
      },
    });
  });

  it("omits empty notes", () => {
    const r = buildBatchRequest(base, TODAY);
    expect(r.ok && "notes" in r.body).toBe(false);
  });

  it("refuses a missing date, never defaulting it to today", () => {
    const r = buildBatchRequest({ ...base, date: "" }, TODAY);
    expect(r).toEqual({ ok: false, error: "Pick the date for all." });
  });

  it("refuses a future or malformed date, on the batch or on a row", () => {
    expect(buildBatchRequest({ ...base, date: "2026-12-21" }, TODAY).ok).toBe(false);
    expect(buildBatchRequest({ ...base, date: "30/11" }, TODAY).ok).toBe(false);
    expect(buildBatchRequest({ ...base, overrides: { a: "2027-01-01" } }, TODAY).ok).toBe(false);
  });

  it("ignores overrides for jobs that are not selected and blank overrides", () => {
    const r = buildBatchRequest({ ...base, overrides: { zzz: "2026-11-01", a: "" } }, TODAY);
    expect(r.ok && r.body.items).toEqual([{ job_id: "a" }, { job_id: "b" }, { job_id: "c" }]);
  });

  it("needs 1 to 100 jobs", () => {
    expect(buildBatchRequest({ ...base, selected: [] }, TODAY).ok).toBe(false);
    expect(buildBatchRequest({ ...base, selected: Array.from({ length: 101 }, (_, i) => `j${i}`) }, TODAY).ok).toBe(false);
    expect(buildBatchRequest({ ...base, selected: Array.from({ length: 100 }, (_, i) => `j${i}`) }, TODAY).ok).toBe(true);
  });
});

const resp = (over: Partial<BatchResponse> = {}): BatchResponse => ({
  batch_id: "b1", outcome: "no_reply", updated: 3, skipped: 0, undo_until: "2026-12-20T12:00:00+00:00",
  results: [], ...over,
});

describe("batch result text", () => {
  it("summarises in plain words, and the batch Undo text differs from the single-job undo", () => {
    expect(doneSummary(resp())).toBe("3 updated");
    expect(doneSummary(resp({ updated: 2, skipped: 1 }))).toBe("2 updated · 1 skipped");
    expect(doneSummary(resp({ updated: 0, skipped: 2 }))).toBe("Nothing updated · 2 skipped");
  });

  it("keeps skip reasons in plain words and never shows an API code", () => {
    expect(skipText("already rejected")).toBe("already rejected");
    expect(skipText("date before the application date")).toBe("date before the application date");
    expect(skipText("not_allowed_transition")).toBe("could not be updated");
    expect(skipText(null)).toBe("could not be updated");
  });

  it("offers Undo only while the server window is open", () => {
    const now = Date.parse("2026-12-20T11:59:00+00:00");
    expect(canUndo(resp(), now)).toBe(true);
    expect(canUndo(resp(), Date.parse("2026-12-20T12:00:01+00:00"))).toBe(false);
    expect(canUndo(resp({ updated: 0, skipped: 2 }), now)).toBe(false);
  });

  it("reports an Undo that skipped jobs changed elsewhere", () => {
    expect(undoSummary({ batch_id: "b", restored: 3, skipped: [] })).toBe("3 restored");
    expect(undoSummary({ batch_id: "b", restored: 2, skipped: [{ job_id: "x", reason: "changed since" }] }))
      .toBe("2 restored · 1 left as it is (changed since the update)");
  });
});
