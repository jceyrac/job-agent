import { describe, expect, it } from "vitest";
import { orderByPreparation, badgeFor, rowDetail, type Badge } from "./applicationsOrder";

const b = (status: string, needs_you = false): Badge => ({ status, step: null, needs_you });

describe("Applications ordering (spec 054, board S054-Applications)", () => {
  const jobs = [{ id: "a" }, { id: "b" }, { id: "c" }, { id: "d" }, { id: "e" }];
  const badges: Record<string, Badge> = {
    a: b("ready"),
    b: b("running"),
    c: b("needs_you", true),
    d: b("awaiting_approval", true),
  };

  it("puts Needs you first, then Preparing, then Ready, then the rest, keeping order inside a group", () => {
    expect(orderByPreparation(jobs, badges).map((j) => j.id)).toEqual(["c", "d", "b", "a", "e"]);
  });

  it("changes nothing when no job has a run", () => {
    expect(orderByPreparation(jobs, {}).map((j) => j.id)).toEqual(["a", "b", "c", "d", "e"]);
  });

  it("labels the badge", () => {
    expect(badgeFor(badges.c)).toMatchObject({ text: "Needs you", tone: "attention" });
    expect(badgeFor(badges.d)).toMatchObject({ text: "Needs you", tone: "attention" });
    expect(badgeFor(badges.b)).toMatchObject({ text: "Preparing", tone: "active" });
    expect(badgeFor(badges.a)).toMatchObject({ text: "Ready", tone: "done" });
    expect(badgeFor(b("failed"))).toMatchObject({ text: "Failed", tone: "attention" });
    expect(badgeFor(undefined)).toBeNull();
  });

  it("words the second line of a row like the board", () => {
    const now = Date.parse("2026-12-16T12:00:00Z");
    expect(rowDetail({ ...b("awaiting_approval", true) }, now)).toBe("CV to approve");
    expect(rowDetail({ ...b("needs_you", true), missing: 2 }, now)).toBe("2 details missing");
    expect(rowDetail({ ...b("needs_you", true), missing: 1 }, now)).toBe("1 detail missing");
    expect(rowDetail({ ...b("running"), step: "writing" }, now)).toBe("writing the CV");
    expect(rowDetail({ ...b("ready"), updated_at: "2026-12-14T09:00:00Z" }, now)).toBe("approved 2 d ago");
    expect(rowDetail({ ...b("ready"), updated_at: "2026-12-16T09:00:00Z" }, now)).toBe("approved today");
  });
});

import { BUCKETS } from "./applicationsOrder";

describe("Applications tabs (spec 058 C5)", () => {
  it("has To prepare, Sent and Closed, with Sent holding every open application", () => {
    expect(BUCKETS.map((b) => [b.key, b.label])).toEqual([["prepare", "To prepare"], ["sent", "Sent"], ["closed", "Closed"]]);
    expect(BUCKETS.find((b) => b.key === "sent")!.statuses).toEqual(["applied", "interviewing", "offer"]);
  });

  it("leaves To prepare and Closed exactly as before", () => {
    expect(BUCKETS.find((b) => b.key === "prepare")!.statuses).toEqual(["queued", "ready"]);
    expect(BUCKETS.find((b) => b.key === "closed")!.statuses).toEqual(["rejected", "withdrawn", "archived", "expired"]);
  });
});
