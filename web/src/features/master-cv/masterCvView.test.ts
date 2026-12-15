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

const ver = (over: Partial<MasterContent> = {}, extra = {}) => ({
  version: 3, created_at: "2026-12-04T09:00:00Z", author: "app", summary: "Edited 1 bullet",
  export_sha256: "x", content: { ...content, ...over }, ...extra,
});

describe("overviewModel: a summary index (spec 052, board S052-MasterCV)", () => {
  const m = overviewModel(ver());

  it("builds the version line with a readable source", () => {
    expect(m.versionLine).toBe("Version 3 · 4 Dec · App · Edited 1 bullet");
    expect(overviewModel(ver({}, { author: "migration" })).versionLine).toContain("Migration");
    expect(overviewModel(ver({}, { author: "cli" })).versionLine).toContain("CLI");
  });

  it("carries the intro line", () => {
    expect(m.intro).toMatch(/word for word/);
  });

  it("never contains bullet text or per-bullet tags (they live in the role editor)", () => {
    const blob = JSON.stringify(m);
    expect(blob).not.toContain("Always one");
    expect(blob).not.toContain("Maybe one");
    expect(blob).not.toContain("If relevant\"");   // no per-bullet tag; only the count hint
  });

  it("summarises title and profile on one row", () => {
    expect(m.titleProfile).toMatchObject({ label: "Product Lead", hint: "Profile text." });
  });

  it("lists every competency group as its own row, with a count header and the cap", () => {
    expect(m.competenciesHeader).toBe("Competencies · 2");
    expect(m.competencyRows).toHaveLength(2);
    expect(m.competencyRows[0]).toMatchObject({ label: "Strategy", index: 0 });
    expect(m.competencyRows[1].index).toBe(1);
    expect(m.canAddCompetency).toBe(true);
  });

  it("has one row per role with Title — Company, bullet counts and an Always/Optional chip", () => {
    expect(m.experienceHeader).toBe("Experience · 1 role + 1 optional");
    expect(m.roles.map((r) => [r.label, r.hint, r.chip, r.roleId])).toEqual([
      ["Head of Product — Acme", "1 bullet + 1 if relevant", "Always", "r1"],
      ["Advisor — Beta", "0 bullets", "Optional", "r2"],
    ]);
  });

  it("has a More card with Education, Languages and Interests counts", () => {
    expect(m.more.map((r) => [r.label, r.hint])).toEqual([
      ["Education", "1 + 1 optional"], ["Languages", "1"], ["Interests", "1"],
    ]);
  });

  it("previews the notes on one line and explains the contact profile without a row", () => {
    expect(m.notes).toMatchObject({ label: "Notes for the agent", hint: "Notes for the agent." });
    expect(m.contactNote).toMatch(/automatically/);
    expect(m.contactProfile).toEqual({ value: "CH", label: "Swiss contact details", readOnly: true });
  });

  it("tolerates a sparse document", () => {
    const s = overviewModel(ver({} , { content: {} as MasterContent }));
    expect(s.roles).toEqual([]);
    expect(s.competenciesHeader).toBe("Competencies · 0");
  });
});
