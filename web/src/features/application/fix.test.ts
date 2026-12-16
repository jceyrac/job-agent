import { describe, expect, it } from "vitest";
import { FIX_COPY, canContinue, decisionOutcome, fixBody, fixFields, fixSubtitle } from "./fix";
import type { RunView } from "./preparation";

const run = (fields: string[], seq = 2): RunView => ({
  id: "r", job_id: "j", status: "needs_you", step: "analysing", error: null,
  gate: { kind: "fix", seq, fields },
});

describe("Fix screen view model (spec 054, board S054-Fix)", () => {
  it("shows only the fields the gate names, in a stable order", () => {
    expect(fixFields(run(["company"])).map((f) => f.label)).toEqual(["Company"]);
    expect(fixFields(run(["contact_profile", "title", "company"])).map((f) => f.key))
      .toEqual(["title", "company", "contact_profile"]);
  });

  it("offers Swiss and French for the contact profile", () => {
    const f = fixFields(run(["contact_profile"]))[0];
    expect(f.kind).toBe("choice");
    expect(f.options).toEqual([{ value: "swiss", label: "Swiss" }, { value: "french", label: "French" }]);
  });

  it("keeps Continue disabled until every shown field is filled", () => {
    const fields = fixFields(run(["company", "contact_profile"]));
    expect(canContinue(fields, {})).toBe(false);
    expect(canContinue(fields, { company: "Acme" })).toBe(false);
    expect(canContinue(fields, { company: "   ", contact_profile: "swiss" })).toBe(false);
    expect(canContinue(fields, { company: "Acme", contact_profile: "swiss" })).toBe(true);
  });

  it("builds the decision body with the gate sequence and only the shown fields", () => {
    expect(fixBody(run(["company"], 5), { company: " Acme AG ", title: "ignored" }))
      .toEqual({ kind: "fix", gate_seq: 5, company: "Acme AG" });
  });

  it("has plain Continue and Stop copy", () => {
    expect(FIX_COPY.continue).toBe("Continue");
    expect(FIX_COPY.stop).toBe("Stop");
    expect(fixSubtitle(2)).toBe("Stopped: 2 details needed");
    expect(fixSubtitle(1)).toBe("Stopped: 1 detail needed");
  });

  it("turns a 409 already_decided into the new state", () => {
    const current = { ...run([]), status: "queued", gate: null };
    expect(decisionOutcome(409, { error: "already_decided", run: current }))
      .toEqual({ kind: "already", run: current });
  });

  it("turns a 422 into the missing field names, a 200 into the run", () => {
    expect(decisionOutcome(422, { error: "validation_error", fields: ["company"] }))
      .toEqual({ kind: "missing", fields: ["company"] });
    expect(decisionOutcome(200, { run: run([]) })).toEqual({ kind: "ok", run: run([]) });
    expect(decisionOutcome(500, {})).toEqual({ kind: "error" });
  });
});
