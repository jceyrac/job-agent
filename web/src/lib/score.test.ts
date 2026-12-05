import { describe, expect, it } from "vitest";
import { activeScore } from "./score";

describe("activeScore", () => {
  it("picks the active profile's score, matching the Feed (U2)", () => {
    const scores = [
      { profile_id: "prof-a", score: 5, reason: "low" },
      { profile_id: "prof-b", score: 8, reason: "good" },
    ];
    expect(activeScore(scores, "prof-b")).toEqual(scores[1]);
  });

  it("falls back to the first score when the profile id is absent", () => {
    const scores = [{ profile_id: "prof-a", score: 5, reason: "low" }];
    expect(activeScore(scores, null)).toEqual(scores[0]);
  });

  it("falls back to the first score when no score matches the profile", () => {
    const scores = [{ profile_id: "prof-a", score: 5, reason: "low" }];
    expect(activeScore(scores, "prof-z")).toEqual(scores[0]);
  });

  it("returns undefined for an empty list", () => {
    expect(activeScore([], "prof-a")).toBeUndefined();
  });
});
