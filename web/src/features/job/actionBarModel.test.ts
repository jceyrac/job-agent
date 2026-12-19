import { describe, expect, it } from "vitest";
import type { Transition } from "../../lib/api";
import { barModel } from "./actionBarModel";

const t = (status: string, label: string, extra: object = {}): Transition =>
  ({ status, label, kind: "move", requires_reason: false, requires_date: false, ...extra }) as Transition;
const ALL = [t("queued", "To prepare"), t("applied", "Applied", { requires_date: true }), t("archived", "Archive", { requires_reason: true })];

describe("job page action bar (spec 054, staging feedback)", () => {
  it("with the CV agent: primary is the prepare action, Applied and Archive follow, To prepare moves to the menu", () => {
    const m = barModel(ALL, true);
    expect(m.primary).toBe("prepare");
    expect(m.secondary.map((x) => x.label)).toEqual(["Applied", "Archive"]);
    expect(m.saveForLater?.label).toBe("Save for later");
    expect(m.saveForLater?.status).toBe("queued");
  });

  it("without the CV agent: the old bar, To prepare stays primary and there is no menu item", () => {
    const m = barModel(ALL, false);
    expect(m.primary).toBe("queued");
    expect(m.secondary.map((x) => x.label)).toEqual(["Applied", "Archive"]);
    expect(m.saveForLater).toBeNull();
  });

  it("a job already queued has no Save for later, the prepare action stays", () => {
    const m = barModel(ALL.filter((x) => x.status !== "queued"), true);
    expect(m.primary).toBe("prepare");
    expect(m.saveForLater).toBeNull();
  });

  it("other plain moves stay in the bar after the dated ones and Archive", () => {
    const m = barModel([...ALL, t("withdrawn", "Withdrawn", { requires_date: true }), t("new", "Back to new")], true);
    expect(m.secondary.map((x) => x.label)).toEqual(["Applied", "Withdrawn", "Archive", "Back to new"]);
  });
});

describe("after the CV is approved (job is ready) Applied must be offered and enabled", () => {
  const READY = [t("applied", "Applied", { requires_date: true }), t("archived", "Archive", { requires_reason: true }), t("queued", "To prepare")];
  it("keeps Applied in the secondary buttons next to the primary View CV", () => {
    const m = barModel(READY, true);
    expect(m.primary).toBe("prepare");
    expect(m.secondary.map((x) => x.status)).toEqual(["applied", "archived"]);
  });
});
