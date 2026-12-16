// View model for the Fix screen (spec 054, board S054-Fix): only what the run's gate asks for.
import type { RunView } from "./preparation";

export interface FixField {
  key: "title" | "company" | "contact_profile";
  label: string;
  kind: "text" | "choice";
  options?: { value: string; label: string }[];
}

const ORDER: FixField[] = [
  { key: "title", label: "Job title", kind: "text" },
  { key: "company", label: "Company", kind: "text" },
  {
    key: "contact_profile", label: "Contact details", kind: "choice",
    options: [{ value: "swiss", label: "Swiss" }, { value: "french", label: "French" }],
  },
];

export const FIX_COPY = {
  continue: "Continue",
  stop: "Stop",
  intro: "The agent could not read these from the job ad. Fill them in and it continues.",
  contactHint: "The location is unclear, so please choose.",
  required: "Required",
} as const;

export function fixSubtitle(n: number): string {
  return `Stopped: ${n} detail${n === 1 ? "" : "s"} needed`;
}

export function fixFields(run: RunView | null): FixField[] {
  const asked = new Set(run?.gate?.fields ?? []);
  return ORDER.filter((f) => asked.has(f.key));
}

export type FixValues = Partial<Record<FixField["key"], string>>;

export function canContinue(fields: FixField[], values: FixValues): boolean {
  return fields.length > 0 && fields.every((f) => (values[f.key] ?? "").trim() !== "");
}

export function fixBody(run: RunView, values: FixValues) {
  const body: Record<string, string | number> = { kind: "fix", gate_seq: run.gate?.seq ?? 0 };
  for (const f of fixFields(run)) body[f.key] = (values[f.key] ?? "").trim();
  return body;
}

export type DecisionOutcome =
  | { kind: "ok"; run: RunView }
  | { kind: "already"; run: RunView | null }
  | { kind: "missing"; fields: string[] }
  | { kind: "error" };

export function decisionOutcome(status: number, body: unknown): DecisionOutcome {
  const b = (body ?? {}) as { run?: RunView | null; error?: string; fields?: string[] };
  if (status === 200 && b.run) return { kind: "ok", run: b.run };
  if (status === 409 && b.error === "already_decided") return { kind: "already", run: b.run ?? null };
  if (status === 422 && Array.isArray(b.fields)) return { kind: "missing", fields: b.fields };
  return { kind: "error" };
}
