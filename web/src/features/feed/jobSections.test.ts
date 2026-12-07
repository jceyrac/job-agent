import { describe, expect, it } from "vitest";
import {
  isOpenByDefault,
  presentSections,
  SECTION_LABELS,
  SECTION_ORDER,
} from "./jobSections";

describe("jobSections reading order (E6/T023)", () => {
  it("renders sections in the fixed order", () => {
    expect(SECTION_ORDER).toEqual([
      "responsibilities",
      "requirements",
      "nice_to_have",
      "benefits",
      "about_the_role",
      "about_the_company",
      "other",
    ]);
  });

  it("opens only Responsibilities and Requirements by default", () => {
    expect(isOpenByDefault("responsibilities")).toBe(true);
    expect(isOpenByDefault("requirements")).toBe(true);
    expect(isOpenByDefault("benefits")).toBe(false);
    expect(isOpenByDefault("about_the_company")).toBe(false);
    expect(isOpenByDefault("other")).toBe(false);
  });

  it("returns only the present sections, in order", () => {
    expect(
      presentSections({ benefits: "b", requirements: "r", other: "o" }),
    ).toEqual(["requirements", "benefits", "other"]);
  });

  it("returns empty for no sections (raw fallback)", () => {
    expect(presentSections(null)).toEqual([]);
    expect(presentSections({})).toEqual([]);
  });

  it("labels every section", () => {
    for (const key of SECTION_ORDER) {
      expect(SECTION_LABELS[key]).toBeTruthy();
    }
  });
});
