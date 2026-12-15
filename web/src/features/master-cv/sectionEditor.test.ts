import { describe, expect, it } from "vitest";
import type { MasterContent } from "./masterCvView";
import {
  addEntry, canAdd, competenciesCapMessage, editEntry, editText, entryErrors, fieldKind, listRows,
  moveEntry, moveFlags, removeEntry, setEducationUse, textError,
} from "./sectionEditor";

const e = (id: string, label: string) => ({ id, label, text: `${label} text` });
const base = (): MasterContent => ({
  title: "T", profile: "P", notes: "N", contact_profile: "CH",
  competencies: [e("c1", "A"), e("c2", "B"), e("c3", "C")],
  roles: [], optional_roles: [],
  education: [e("e1", "MSc")], optional_education: [e("e2", "Course")],
  languages: [e("l1", "English")], interests: [e("i1", "Hiking")],
});
const many = (n: number) => ({ ...base(), competencies: Array.from({ length: n }, (_, i) => e(`c${i}`, `L${i}`)) });

describe("text editor (title, profile, notes)", () => {
  it("edits one field immutably", () => {
    const src = base();
    expect(editText(src, "profile", "New profile").profile).toBe("New profile");
    expect(editText(src, "notes", "x").notes).toBe("x");
    expect(src.profile).toBe("P");
  });
  it("shows the server's message for a field", () => {
    const errs = [{ path: "profile", message: "Remove the long dash from this line." }];
    expect(textError(errs, "profile")).toBe("Remove the long dash from this line.");
    expect(textError(errs, "title")).toBeUndefined();
  });
});

describe("list editor", () => {
  it("edits, adds (no client id) and removes entries", () => {
    const m = editEntry(base(), "languages", 0, { text: "C2" });
    expect(m.languages[0]).toMatchObject({ id: "l1", label: "English", text: "C2" });
    const a = addEntry(m, "interests");
    expect(a.interests).toHaveLength(2);
    expect(a.interests[1]).toEqual({ label: "", text: "" });
    expect(removeEntry(a, "interests", 0).interests).toHaveLength(1);
  });

  it("reorders with clamping, keeping ids", () => {
    expect(moveEntry(base(), "competencies", 0, 1).competencies.map((x) => x.id)).toEqual(["c2", "c1", "c3"]);
    expect(moveEntry(base(), "competencies", 2, -1).competencies.map((x) => x.id)).toEqual(["c1", "c3", "c2"]);
    expect(moveEntry(base(), "competencies", 0, -1).competencies.map((x) => x.id)).toEqual(["c1", "c2", "c3"]);
    expect(moveEntry(base(), "competencies", 2, 1).competencies.map((x) => x.id)).toEqual(["c1", "c2", "c3"]);
  });

  it("caps competencies at 10 with the message", () => {
    expect(canAdd(many(9), "competencies")).toBe(true);
    expect(canAdd(many(10), "competencies")).toBe(false);
    expect(addEntry(many(10), "competencies").competencies).toHaveLength(10);
    expect(canAdd(many(10), "languages")).toBe(true);
    expect(competenciesCapMessage(many(10))).toBe("At most 10 competencies (you have 10).");
    expect(competenciesCapMessage(many(11))).toBe("At most 10 competencies (you have 11).");
    expect(competenciesCapMessage(many(3))).toBeUndefined();
  });

  it("moves education between Always and If relevant", () => {
    const m = setEducationUse(base(), "education", 0, "optional");
    expect(m.education).toEqual([]);
    expect(m.optional_education.map((x) => x.id)).toEqual(["e2", "e1"]);
    const back = setEducationUse(m, "optional_education", 0, "always");
    expect(back.education.map((x) => x.id)).toEqual(["e2"]);
    expect(setEducationUse(base(), "education", 0, "always")).toEqual(base());
  });

  it("maps server errors to entries (validation messages for em dash, spaced dash, cap)", () => {
    const errs = [
      { path: "competencies[1].text", message: "Remove the long dash from this line." },
      { path: "competencies[2]", message: "Competency 3: label and text are required." },
      { path: "competencies", message: "At most 10 competencies (you have 11)." },
      { path: "languages[0].text", message: "Remove ' - ' between words; rephrase the line." },
    ];
    expect(entryErrors(errs, "competencies")).toEqual({
      section: "At most 10 competencies (you have 11).",
      items: { 1: "Remove the long dash from this line.", 2: "Competency 3: label and text are required." },
    });
    expect(entryErrors(errs, "languages")).toEqual({ items: { 0: "Remove ' - ' between words; rephrase the line." } });
    expect(entryErrors(errs, "interests")).toEqual({ items: {} });
  });
});


describe("list rows and field kinds (form-fix boards S052F-*)", () => {
  it("one row per item: label, one-line value, no open form", () => {
    const rows = listRows(base(), ["competencies"]);
    expect(rows.map((r) => [r.key, r.index, r.label, r.hint])).toEqual([
      ["competencies", 0, "A", "A text"], ["competencies", 1, "B", "B text"], ["competencies", 2, "C", "C text"],
    ]);
  });

  it("education rows carry an Always / If relevant chip", () => {
    const c = { ...base(), education: [e("e1", "MSc")], optional_education: [e("e2", "Course")] };
    const rows = listRows(c, ["education", "optional_education"]);
    expect(rows.map((r) => r.chip)).toEqual(["Always", "If relevant"]);
  });

  it("collapses whitespace and keeps the hint on one line", () => {
    const c = { ...base(), languages: [{ id: "l1", label: "French", text: "C2\n  native" }] };
    expect(listRows(c, ["languages"])[0].hint).toBe("C2 native");
  });

  it("first up and last down are disabled", () => {
    expect(moveFlags(3, 0)).toEqual({ up: false, down: true });
    expect(moveFlags(3, 1)).toEqual({ up: true, down: true });
    expect(moveFlags(3, 2)).toEqual({ up: true, down: false });
    expect(moveFlags(1, 0)).toEqual({ up: false, down: false });
  });

  it("short values are single-line inputs; only long text gets a textarea", () => {
    expect(fieldKind("languages", "text")).toBe("input");
    expect(fieldKind("interests", "text")).toBe("input");
    expect(fieldKind("education", "text")).toBe("input");
    expect(fieldKind("competencies", "label")).toBe("input");
    expect(fieldKind("competencies", "text")).toBe("textarea");
  });
});
