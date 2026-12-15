import { describe, expect, it } from "vitest";
import { historyModel } from "./historyView";

const items = [
  { version: 1, created_at: "2026-12-01T08:00:00Z", author: "migration", summary: "Initial version", size_bytes: 12000 },
  { version: 3, created_at: "2026-12-10T08:00:00Z", author: "app", summary: "Profile changed", size_bytes: 12100 },
  { version: 2, created_at: "2026-12-05T08:00:00Z", author: "cli", summary: "Role 1: 1 bullet edited", size_bytes: 12050 },
];

describe("history model (spec 052, US5, board S052-History)", () => {
  const rows = historyModel(items);
  it("lists newest first", () => expect(rows.map((r) => r.version)).toEqual([3, 2, 1]));
  it("shows date, source and the one-line summary", () => {
    expect(rows[0]).toMatchObject({ date: "10 Dec", source: "App", summary: "Profile changed" });
    expect(rows.map((r) => r.source)).toEqual(["App", "CLI", "Migration"]);
  });
  it("marks the newest as current and shows restore as later and disabled", () => {
    expect(rows[0].current).toBe(true);
    expect(rows[1].current).toBe(false);
    for (const r of rows) expect(r.restore).toEqual({ label: "Restore (later)", disabled: true });
  });
  it("is empty for no versions", () => expect(historyModel([])).toEqual([]));
});
