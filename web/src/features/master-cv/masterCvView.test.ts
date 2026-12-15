import { describe, expect, it } from "vitest";
import { overviewModel, type MasterContent } from "./masterCvView";

const content: MasterContent = {
  title: "Product Lead",
  profile: "Profile text.",
  notes: "Notes for the agent.",
  contact_profile: "CH",
  competencies: [
    { id: "c1", label: "Strategy", text: "t1" },
    { id: "c2", label: "Discovery", text: "t2" },
  ],
  roles: [
    {
      id: "r1", title: "Head of Product", dates: "Jan 2024 – Present", sub: "Acme, Zurich",
      bullets: [
        { id: "b1", text: "Always one", use: "always" },
        { id: "b2", text: "Maybe one", use: "if_relevant" },
      ],
    },
  ],
  optional_roles: [
    { id: "r2", title: "Advisor", dates: "2019 – 2020", sub: "Beta", bullets: [] },
  ],
  education: [{ id: "e1", label: "MSc", text: "ETH" }],
  optional_education: [{ id: "e2", label: "Course", text: "Short" }],
  languages: [{ id: "l1", label: "English", text: "C2" }],
  interests: [{ id: "i1", label: "Hiking", text: "Alps" }],
};

describe("overviewModel (spec 052, US1)", () => {
  const m = overviewModel(
    { version: 3, created_at: "2026-12-04T09:00:00Z", author: "app", summary: "Edited 1 bullet", export_sha256: "x", content },
  );

  it("builds the version line with a readable source", () => {
    expect(m.versionLine).toBe("Version 3 · 4 Dec · App · Edited 1 bullet");
    expect(overviewModel({ version: 1, created_at: "2026-12-01T00:00:00Z", author: "migration", summary: "Initial version", export_sha256: "x", content }).versionLine)
      .toContain("Migration");
    expect(overviewModel({ version: 2, created_at: "2026-12-01T00:00:00Z", author: "cli", summary: "s", export_sha256: "x", content }).versionLine)
      .toContain("CLI");
  });

  it("shows the competencies count against the cap of 10", () => {
    expect(m.competenciesCount).toBe("2 of 10");
  });

  it("groups roles Always / Optional and marks each bullet Always / If relevant", () => {
    expect(m.roles.map((r) => [r.title, r.group])).toEqual([
      ["Head of Product", "always"],
      ["Advisor", "optional"],
    ]);
    expect(m.roles[0].bullets.map((b) => [b.text, b.useLabel])).toEqual([
      ["Always one", "Always"],
      ["Maybe one", "If relevant"],
    ]);
  });

  it("splits education into Always / If relevant", () => {
    expect(m.education.map((e) => [e.label, e.useLabel])).toEqual([
      ["MSc", "Always"],
      ["Course", "If relevant"],
    ]);
  });

  it("keeps the notes collapsed and the contact profile read-only", () => {
    expect(m.notesCollapsed).toBe(true);
    expect(m.contactProfile).toEqual({ value: "CH", label: "Swiss contact details", readOnly: true });
    expect(overviewModel({ version: 1, created_at: "2026-12-01T00:00:00Z", author: "app", summary: "s", export_sha256: "x", content: { ...content, contact_profile: "FR" } }).contactProfile.label)
      .toBe("French contact details");
  });

  it("tolerates a sparse document", () => {
    const sparse = overviewModel({ version: 1, created_at: "2026-12-01T00:00:00Z", author: "app", summary: "s", export_sha256: "x", content: {} as MasterContent });
    expect(sparse.roles).toEqual([]);
    expect(sparse.competenciesCount).toBe("0 of 10");
  });
});
