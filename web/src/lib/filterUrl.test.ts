import { describe, expect, it } from "vitest";
import {
  activeCount,
  decodeFilters,
  EMPTY_FILTER,
  encodeFilters,
  FilterState,
} from "./filterUrl";

const full: FilterState = {
  postedWithin: 14,
  workMode: ["remote", "hybrid"],
  geoZone: ["europe"],
  country: [],
  companySize: ["startup", "unknown"],
  sector: [],
  language: ["english"],
  contractType: [],
  source: ["board"],
  monitoredOnly: true,
};

describe("filter URL codec (T021)", () => {
  it("round-trips", () => {
    expect(decodeFilters(encodeFilters(full))).toEqual(full);
  });

  it("preserves unknown values", () => {
    expect(decodeFilters(new URLSearchParams("company_size=unknown")).companySize).toEqual([
      "unknown",
    ]);
  });

  it("clear-all produces the empty filter", () => {
    expect(decodeFilters(new URLSearchParams())).toEqual(EMPTY_FILTER);
    expect(activeCount(EMPTY_FILTER)).toBe(0);
  });

  it("counts active facets", () => {
    // posted + monitored + workMode + geoZone + companySize + language + source
    expect(activeCount(full)).toBe(7);
  });
});
