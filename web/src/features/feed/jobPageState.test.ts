import { describe, expect, it } from "vitest";
import { statusChangeOutcome, statusConfirmation } from "./jobPageState";
import { UndoPayload } from "../../lib/api";

const UNDO: UndoPayload = {
  history_id: 12,
  interaction_id: null,
  previous: { status: "new", notes: null, had_row: true, changed_at: "2026-12-01" },
};

describe("statusConfirmation (J9)", () => {
  it("words a move back to the feed", () => {
    expect(statusConfirmation("new")).toBe("Moved back to the Feed");
  });

  it("appends the date for a dated lifecycle move", () => {
    expect(statusConfirmation("applied", "2026-12-04")).toBe("Marked as applied · 4 Dec");
  });

  it("omits the date when none is supplied", () => {
    expect(statusConfirmation("rejected")).toBe("Marked as rejected");
  });
});

describe("statusChangeOutcome (J9)", () => {
  it("un-archive refreshes in place with a confirmation, not a reload", () => {
    expect(statusChangeOutcome("new", null)).toEqual({
      kind: "refresh",
      confirmation: "Moved back to the Feed",
    });
  });

  it("a dated move refreshes in place", () => {
    expect(statusChangeOutcome("applied", null, "2026-12-04")).toEqual({
      kind: "refresh",
      confirmation: "Marked as applied · 4 Dec",
    });
  });

  it("archive navigates to the feed (undo bar), not an in-place refresh", () => {
    expect(statusChangeOutcome("archived", UNDO)).toEqual({
      kind: "navigate",
      message: "Archived",
      undo: UNDO,
    });
  });
});
