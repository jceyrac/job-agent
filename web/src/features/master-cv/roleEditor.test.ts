import { describe, expect, it } from "vitest";
import type { MasterContent } from "./masterCvView";
import {
  addBullet, canEdit, conflictView, editBullet, editRoleField, errorFor, findRole, interpretSave,
  NEW_ROLE_ID, removeBullet, renameRole, roleErrors, saveBody, setBulletUse, setRoleUse, withNewRole,
} from "./roleEditor";

const base = (): MasterContent => ({
  title: "T", profile: "P", notes: "", contact_profile: "CH",
  competencies: [],
  roles: [
    { id: "r1", title: "Head of Product", dates: "Jan 2024 – Present", sub: "Acme", bullets: [
      { id: "b1", text: "one", use: "always" }, { id: "b2", text: "two", use: "always" }] },
    { id: "r2", title: "PM", dates: "2020 – 2021", sub: "Beta", bullets: [] },
  ],
  optional_roles: [{ id: "r3", title: "Advisor", dates: "2019 – 2020", sub: "Gamma", bullets: [] }],
  education: [], optional_education: [], languages: [], interests: [],
});

describe("role editor state (spec 052, US2)", () => {
  it("edits a bullet without touching the others or the source document", () => {
    const src = base();
    const out = editBullet(src, "r1", "b1", "one fixed");
    expect(findRole(out, "r1")!.role.bullets.map((b) => b.text)).toEqual(["one fixed", "two"]);
    expect(src.roles[0].bullets[0].text).toBe("one");           // immutable update
  });

  it("adds a bullet (no client id: the server fills it) and removes one", () => {
    const added = addBullet(base(), "r2", "new bullet");
    const nb = findRole(added, "r2")!.role.bullets[0];
    expect(nb.text).toBe("new bullet");
    expect(nb.use).toBe("always");
    expect(nb.id).toBeUndefined();
    expect(findRole(removeBullet(added, "r1", "b1"), "r1")!.role.bullets.map((b) => b.id)).toEqual(["b2"]);
  });

  it("marks a bullet 'If relevant' and back", () => {
    const m = setBulletUse(base(), "r1", "b2", "if_relevant");
    expect(findRole(m, "r1")!.role.bullets[1].use).toBe("if_relevant");
    expect(findRole(setBulletUse(m, "r1", "b2", "always"), "r1")!.role.bullets[1].use).toBe("always");
  });

  it("toggles a role between 'In every CV' and 'Only if relevant', keeping its bullets and id", () => {
    const m = setRoleUse(base(), "r1", "optional");
    expect(m.roles.map((r) => r.id)).toEqual(["r2"]);
    expect(m.optional_roles.map((r) => r.id)).toEqual(["r3", "r1"]);
    expect(findRole(m, "r1")!.group).toBe("optional");
    expect(findRole(m, "r1")!.role.bullets).toHaveLength(2);
    expect(setRoleUse(m, "r1", "always").roles.map((r) => r.id)).toEqual(["r2", "r1"]);
    expect(setRoleUse(base(), "r1", "always").roles.map((r) => r.id)).toEqual(["r1", "r2"]);   // no-op
  });

  it("renaming a role keeps its bullets (they travel with the role, not the title)", () => {
    const m = renameRole(base(), "r1", "Director of Product");
    const r = findRole(m, "r1")!.role;
    expect(r.title).toBe("Director of Product");
    expect(r.bullets.map((b) => b.id)).toEqual(["b1", "b2"]);
  });

  it("editing is available only when web actions are enabled", () => {
    expect(canEdit(true)).toBe(true);
    expect(canEdit(false)).toBe(false);
  });

  it("the save body sends based_on and the whole document", () => {
    const b = saveBody(3, base());
    expect(b.based_on).toBe(3);
    expect(b.content.title).toBe("T");
  });

  it("maps server field errors to the role and its bullets with plain words", () => {
    const errors = [
      { path: "roles[0].dates", message: "Role 1: dates should look like 'Jan 2021 – Sep 2021'." },
      { path: "roles[0].bullets[1]", message: "Remove ' - ' between words." },
      { path: "profile", message: "Remove the long dash from this line." },
    ];
    const m = base();
    expect(roleErrors(m, "r1", errors)).toEqual({
      dates: "Role 1: dates should look like 'Jan 2021 – Sep 2021'.",
      bullets: { 1: "Remove ' - ' between words." },
    });
    expect(roleErrors(m, "r2", errors)).toEqual({ bullets: {} });
    expect(errorFor(errors, "profile")).toBe("Remove the long dash from this line.");
    expect(errorFor(errors, "title")).toBeUndefined();
  });

  it("interprets the save response: saved, conflict, invalid, other", () => {
    expect(interpretSave(200, { version: 4 }).kind).toBe("saved");
    expect(interpretSave(409, { error: "conflict", message: "m", current_version: 5 }))
      .toEqual({ kind: "conflict", currentVersion: 5 });
    const inv = interpretSave(422, { error: "validation_error", message: "invalid master CV",
      errors: [{ path: "profile", message: "x" }] });
    expect(inv).toEqual({ kind: "invalid", errors: [{ path: "profile", message: "x" }] });
    expect(interpretSave(500, {}).kind).toBe("error");
    expect(interpretSave(422, { error: "validation_error", message: "Invalid request" }).kind).toBe("error");
  });

  it("S6: after a conflict the edited text stays visible and copyable, and reload asks first", () => {
    const draft = editBullet(base(), "r1", "b1", "my careful rewrite");
    const v = conflictView(draft, "r1", 5);
    expect(v.banner).toContain("version 5");
    expect(v.copyableText).toContain("my careful rewrite");
    expect(v.reloadNeedsConfirmation).toBe(true);
    expect(v.reloadConfirmMessage).toMatch(/discard/i);
    // the draft is untouched by building the view
    expect(findRole(draft, "r1")!.role.bullets[0].text).toBe("my careful rewrite");
  });
});

describe("adding a role (spec 052, V2: + Add on Experience)", () => {
  it("appends an empty role to 'In every CV' with no server-owned id", () => {
    const src = base();
    const out = withNewRole(src);
    expect(src.roles).toHaveLength(2);                          // immutable
    expect(out.roles).toHaveLength(3);
    const r = findRole(out, NEW_ROLE_ID)!;
    expect(r.group).toBe("always");
    expect(r.role).toMatchObject({ title: "", dates: "", sub: "", bullets: [] });
  });

  it("edits dates and employer of any role", () => {
    const m = editRoleField(editRoleField(withNewRole(base()), NEW_ROLE_ID, "dates", "Jan 2026 – Present"),
      NEW_ROLE_ID, "sub", "New Co, Zurich");
    expect(findRole(m, NEW_ROLE_ID)!.role).toMatchObject({ dates: "Jan 2026 – Present", sub: "New Co, Zurich" });
    expect(findRole(editRoleField(base(), "r1", "sub", "X"), "r1")!.role.sub).toBe("X");
  });

  it("the save body drops the temporary id so the server fills ids, and keeps real ids", () => {
    const m = addBullet(renameRole(withNewRole(base()), NEW_ROLE_ID, "Chief Product Officer"), NEW_ROLE_ID, "Led X");
    const body = saveBody(2, m);
    const added = body.content.roles[2];
    expect("id" in added).toBe(false);
    expect(added.title).toBe("Chief Product Officer");
    expect(body.content.roles[0].id).toBe("r1");
    expect(findRole(m, NEW_ROLE_ID)).not.toBeNull();            // the draft keeps its temp id
  });

  it("maps server errors of the new role (same validation as any role)", () => {
    const m = withNewRole(base());
    const errors = [
      { path: "roles[2].title", message: "Role 3: the title is empty." },
      { path: "roles[2].dates", message: "Role 3: the dates are empty." },
    ];
    expect(roleErrors(m, NEW_ROLE_ID, errors)).toEqual({
      title: "Role 3: the title is empty.", dates: "Role 3: the dates are empty.", bullets: {},
    });
  });

  it("a new role can be moved to 'Only if relevant'", () => {
    const m = setRoleUse(withNewRole(base()), NEW_ROLE_ID, "optional");
    expect(findRole(m, NEW_ROLE_ID)!.group).toBe("optional");
  });
});
