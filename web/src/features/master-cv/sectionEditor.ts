// State helpers for the text and list editors (spec 052, US3). Pure and immutable.
// New entries carry no id: the server fills ids, never the client. The master text is
// personal data: nothing here logs it.
import { MAX_COMPETENCIES, type MasterContent, type MasterEntry } from "./masterCvView";
import type { FieldError } from "./roleEditor";

export type TextField = "title" | "profile" | "notes";
export type ListKey = "competencies" | "education" | "optional_education" | "languages" | "interests";
export type NewEntry = Omit<MasterEntry, "id"> & { id?: string };

export function editText(c: MasterContent, field: TextField, value: string): MasterContent {
  return { ...c, [field]: value };
}

export function textError(errors: FieldError[], field: TextField): string | undefined {
  return errors.find((e) => e.path === field)?.message;
}

const list = (c: MasterContent, key: ListKey): MasterEntry[] => (c[key] ?? []) as MasterEntry[];
const withList = (c: MasterContent, key: ListKey, next: NewEntry[]): MasterContent =>
  ({ ...c, [key]: next }) as MasterContent;

export function editEntry(c: MasterContent, key: ListKey, index: number, patch: Partial<NewEntry>): MasterContent {
  return withList(c, key, list(c, key).map((e, i) => (i === index ? { ...e, ...patch } : e)));
}

export function canAdd(c: MasterContent, key: ListKey): boolean {
  return key !== "competencies" || list(c, key).length < MAX_COMPETENCIES;
}

export function addEntry(c: MasterContent, key: ListKey): MasterContent {
  return canAdd(c, key) ? withList(c, key, [...list(c, key), { label: "", text: "" }]) : c;
}

export function removeEntry(c: MasterContent, key: ListKey, index: number): MasterContent {
  return withList(c, key, list(c, key).filter((_, i) => i !== index));
}

/** Move an entry one place up (-1) or down (+1); out of range is a no-op. */
export function moveEntry(c: MasterContent, key: ListKey, index: number, dir: -1 | 1): MasterContent {
  const items = [...list(c, key)];
  const to = index + dir;
  if (index < 0 || index >= items.length || to < 0 || to >= items.length) return c;
  [items[index], items[to]] = [items[to], items[index]];
  return withList(c, key, items);
}

export function competenciesCapMessage(c: MasterContent): string | undefined {
  const n = list(c, "competencies").length;
  return n >= MAX_COMPETENCIES ? `At most ${MAX_COMPETENCIES} competencies (you have ${n}).` : undefined;
}

/** Education Always (education) <-> If relevant (optional_education). */
export function setEducationUse(
  c: MasterContent, from: "education" | "optional_education", index: number, to: "always" | "optional",
): MasterContent {
  const target = to === "always" ? "education" : "optional_education";
  if (from === target) return c;
  const item = list(c, from)[index];
  if (!item) return c;
  return withList(withList(c, from, list(c, from).filter((_, i) => i !== index)), target,
    [...list(c, target), item]);
}

/** Server errors for one list: a section-level message and one per entry index. */
export function entryErrors(errors: FieldError[], key: ListKey): { section?: string; items: Record<number, string> } {
  const out: { section?: string; items: Record<number, string> } = { items: {} };
  const re = new RegExp(`^${key}\\[(\\d+)\\]`);
  for (const e of errors) {
    if (e.path === key) out.section = e.message;
    else {
      const m = re.exec(e.path);
      if (m && out.items[Number(m[1])] === undefined) out.items[Number(m[1])] = e.message;
    }
  }
  return out;
}

export interface ListRow {
  key: ListKey; index: number; id?: string; label: string; hint: string; chip?: "Always" | "If relevant";
}

/** One summary row per item, for the list screens (never an open form). */
export function listRows(c: MasterContent, keys: ListKey[]): ListRow[] {
  return keys.flatMap((key) => list(c, key).map((e, index) => ({
    key, index, id: e.id, label: e.label, hint: (e.text ?? "").replace(/\s+/g, " ").trim(),
    chip: key === "education" ? "Always" as const : key === "optional_education" ? "If relevant" as const : undefined,
  })));
}

export function moveFlags(count: number, index: number): { up: boolean; down: boolean } {
  return { up: index > 0, down: index < count - 1 };
}

/** Short values are 44 px inputs; only the competency skills are long enough for a textarea. */
export function fieldKind(key: ListKey, field: "label" | "text"): "input" | "textarea" {
  return key === "competencies" && field === "text" ? "textarea" : "input";
}
