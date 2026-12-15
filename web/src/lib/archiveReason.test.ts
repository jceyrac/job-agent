/// <reference types="vite/client" />
import { describe, expect, it } from "vitest";
import { archiveState, ARCHIVE_REASONS } from "./archiveReason";

describe("archive reason rule (PO)", () => {
  it("offers the five reasons and Other", () => {
    expect(ARCHIVE_REASONS).toEqual(["Not a PM role", "Location / remote", "Seniority", "Company", "Already seen", "Other"]);
  });

  it("no reason chosen: disabled with a hint, no note field", () => {
    expect(archiveState(null, "")).toEqual({ showNote: false, canArchive: false, hint: "Choose a reason", notes: null });
  });

  it("a specific reason enables Archive, no note field, the reason alone is stored", () => {
    for (const r of ARCHIVE_REASONS.filter((x) => x !== "Other")) {
      expect(archiveState(r, "")).toEqual({ showNote: false, canArchive: true, hint: null, notes: r });
      expect(archiveState(r, "ignored typed text").notes).toBe(r);   // a stale note never leaks into a specific reason
    }
  });

  it("Other without a note: note field shown, Archive disabled with a hint", () => {
    expect(archiveState("Other", "")).toEqual({ showNote: true, canArchive: false, hint: "Add a short note for Other", notes: null });
    expect(archiveState("Other", "   ").canArchive).toBe(false);
  });

  it("Other with a note: enabled, stored as 'Other: <note>'", () => {
    expect(archiveState("Other", "  too junior ")).toEqual({ showNote: true, canArchive: true, hint: null, notes: "Other: too junior" });
  });
});

const pages = import.meta.glob(["./../features/job/ActionBar.tsx", "./../features/feed/FeedPage.tsx"], { query: "?raw", import: "default", eager: true }) as Record<string, string>;
describe("both archive sheets use the one rule", () => {
  for (const [name, src] of Object.entries(pages)) {
    it(`${name}: shared ArchiveSheet, no own note input or reason list`, () => {
      expect(src).toMatch(/<ArchiveSheet\b/);
      expect(src).not.toMatch(/Optional note[\s\S]{0,80}Archive reason|const REASONS/);
      expect(src).not.toMatch(/aria-label="Archive reason"/);
    });
  }
});
