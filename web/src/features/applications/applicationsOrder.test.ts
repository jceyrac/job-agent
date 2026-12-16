import { describe, expect, it } from "vitest";
import { orderByPreparation, badgeFor, type Badge } from "./applicationsOrder";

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
    expect(badgeFor(badges.c)).toEqual({ text: "Needs you", detail: "Details missing", tone: "attention" });
    expect(badgeFor(badges.d)).toEqual({ text: "Needs you", detail: "CV to approve", tone: "attention" });
    expect(badgeFor(badges.b)).toEqual({ text: "Preparing", detail: null, tone: "active" });
    expect(badgeFor(badges.a)).toEqual({ text: "Ready", detail: null, tone: "done" });
    expect(badgeFor(b("failed"))).toEqual({ text: "Failed", detail: "Open to retry", tone: "attention" });
    expect(badgeFor(undefined)).toBeNull();
  });
});
