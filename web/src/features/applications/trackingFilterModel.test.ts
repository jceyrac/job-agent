import { describe, expect, it } from "vitest";
import {
  EMPTY_TRACKING, activeCount, appliedRange, chips, clearChip, lastNewsBefore, trackingQuery, type TrackingFilter,
} from "./trackingFilterModel";

const TODAY = new Date(2026, 11, 20); // 20 Dec 2026, local

describe("tracking filter model (spec 058, S058-Filters)", () => {
  it("has no filter by default and sends only the default sort", () => {
    expect(activeCount(EMPTY_TRACKING)).toBe(0);
    expect(trackingQuery(EMPTY_TRACKING, TODAY)).toBe("sort=last_news");
    expect(chips(EMPTY_TRACKING, TODAY)).toEqual([]);
  });

  it("turns the applied-date presets into inclusive ranges", () => {
    const f = (p: TrackingFilter["appliedPreset"]): TrackingFilter => ({ ...EMPTY_TRACKING, appliedPreset: p });
    expect(appliedRange(f("this_month"), TODAY)).toEqual({ from: "2026-12-01", to: "2026-12-20" });
    expect(appliedRange(f("last_month"), TODAY)).toEqual({ from: "2026-11-01", to: "2026-11-30" });
    expect(appliedRange(f("last_3_months"), TODAY)).toEqual({ from: "2026-09-20", to: "2026-12-20" });
    expect(appliedRange(f("any"), TODAY)).toEqual({});
  });

  it("handles year boundaries and short months", () => {
    const jan = new Date(2027, 0, 5);
    expect(appliedRange({ ...EMPTY_TRACKING, appliedPreset: "last_month" }, jan)).toEqual({ from: "2026-12-01", to: "2026-12-31" });
    const mar31 = new Date(2027, 2, 31);
    expect(appliedRange({ ...EMPTY_TRACKING, appliedPreset: "last_3_months" }, mar31).from).toBe("2026-12-31");
    expect(appliedRange({ ...EMPTY_TRACKING, appliedPreset: "last_month" }, mar31)).toEqual({ from: "2027-02-01", to: "2027-02-28" });
  });

  it("uses the custom range as typed, ignoring half-typed dates", () => {
    const f: TrackingFilter = { ...EMPTY_TRACKING, appliedPreset: "custom", from: "2026-10-05", to: "" };
    expect(appliedRange(f, TODAY)).toEqual({ from: "2026-10-05" });
    expect(appliedRange({ ...f, from: "5 Oct" }, TODAY)).toEqual({});
  });

  it("computes the last-news cut-off: older than N days means before today minus N", () => {
    expect(lastNewsBefore({ ...EMPTY_TRACKING, lastNewsOlderThan: 14 }, TODAY)).toBe("2026-12-06");
    expect(lastNewsBefore({ ...EMPTY_TRACKING, lastNewsOlderThan: 30 }, TODAY)).toBe("2026-11-20");
    expect(lastNewsBefore({ ...EMPTY_TRACKING, lastNewsOlderThan: 60 }, TODAY)).toBe("2026-10-21");
    expect(lastNewsBefore(EMPTY_TRACKING, TODAY)).toBeUndefined();
  });

  it("builds the query string", () => {
    const f: TrackingFilter = { statuses: ["applied", "interviewing"], appliedPreset: "last_month", from: "", to: "", lastNewsOlderThan: 30 };
    const q = new URLSearchParams(trackingQuery(f, TODAY));
    expect(q.getAll("status")).toEqual(["applied", "interviewing"]);
    expect(q.get("applied_from")).toBe("2026-11-01");
    expect(q.get("applied_to")).toBe("2026-11-30");
    expect(q.get("last_news_before")).toBe("2026-11-20");
    expect(q.get("sort")).toBe("last_news");
  });

  it("counts one active filter per group and lists removable chips", () => {
    const f: TrackingFilter = { statuses: ["applied"], appliedPreset: "this_month", from: "", to: "", lastNewsOlderThan: 14 };
    expect(activeCount(f)).toBe(3);
    expect(chips(f, TODAY).map((c) => c.label)).toEqual(["Applied", "Applied this month", "No news for 14+ days"]);
  });

  it("removes one chip at a time and clears the rest untouched", () => {
    const f: TrackingFilter = { statuses: ["applied"], appliedPreset: "this_month", from: "", to: "", lastNewsOlderThan: 14 };
    const keys = chips(f, TODAY).map((c) => c.key);
    expect(clearChip(f, keys[0]).statuses).toEqual([]);
    expect(clearChip(f, keys[1]).appliedPreset).toBe("any");
    expect(clearChip(f, keys[2]).lastNewsOlderThan).toBeNull();
    expect(activeCount(clearChip(clearChip(clearChip(f, keys[0]), keys[1]), keys[2]))).toBe(0);
  });

  it("labels a custom range with its dates", () => {
    const f: TrackingFilter = { ...EMPTY_TRACKING, appliedPreset: "custom", from: "2026-10-01", to: "2026-10-31" };
    expect(chips(f, TODAY)[0].label).toBe("Applied 2026-10-01 to 2026-10-31");
  });
});
