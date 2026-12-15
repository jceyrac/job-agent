// View model for the Master CV overview (spec 052, US1). Pure functions only,
// so they are unit-tested without a DOM (same style as jobPageState.ts).
// The master text is personal data: nothing here logs it.
import { shortDate } from "../../lib/format";

export interface MasterBullet {
  id?: string; // a new bullet has no id: the server fills it
  text: string;
  use: "always" | "if_relevant";
}
export interface MasterRole {
  id: string; title: string; dates: string; sub: string; bullets: MasterBullet[];
}
export interface MasterEntry { id: string; label: string; text: string }
export interface MasterContent {
  title: string;
  profile: string;
  notes: string;
  contact_profile: "CH" | "FR" | string;
  competencies: MasterEntry[];
  roles: MasterRole[];
  optional_roles: MasterRole[];
  education: MasterEntry[];
  optional_education: MasterEntry[];
  languages: MasterEntry[];
  interests: MasterEntry[];
}

export interface MasterVersion {
  version: number;
  created_at: string;
  author: string;
  summary: string;
  export_sha256: string;
  content: MasterContent;
}

export const MAX_COMPETENCIES = 10;

const SOURCES: Record<string, string> = { app: "App", cli: "CLI", migration: "Migration" };

export function sourceLabel(author: string): string {
  return SOURCES[author] ?? author;
}

export function versionLine(v: Pick<MasterVersion, "version" | "created_at" | "author" | "summary">): string {
  return `Version ${v.version} · ${shortDate(v.created_at.slice(0, 10))} · ${sourceLabel(v.author)} · ${v.summary}`;
}

export function useLabel(use: string): "Always" | "If relevant" {
  return use === "if_relevant" ? "If relevant" : "Always";
}

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** "Employer, City" -> "Employer". */
export function companyOf(sub: string): string {
  return (sub ?? "").split(",")[0].trim();
}

export const INTRO =
  "The agent builds every CV from this content. It copies roles and bullets word for word, and only writes the title and profile for each job.";

export interface IndexRow {
  id: string;
  label: string;
  hint: string;
  chip?: "Always" | "Optional";
  roleId?: string; // rows that open the role editor
}

// The overview is a summary index (board S052-MasterCV): one row per item with a
// one-line hint. Bullets and full texts live in the editors, never here.
export function overviewModel(v: MasterVersion) {
  const c = v.content;
  const roles = [
    ...(c.roles ?? []).map((r) => ({ r, chip: "Always" as const })),
    ...(c.optional_roles ?? []).map((r) => ({ r, chip: "Optional" as const })),
  ];
  const comps = c.competencies ?? [];
  const eduN = (c.education ?? []).length;
  const eduOpt = (c.optional_education ?? []).length;
  const notes = (c.notes ?? "").replace(/\s+/g, " ").trim();
  return {
    versionLine: versionLine(v),
    intro: INTRO,
    titleProfile: { id: "title-profile", label: c.title ?? "", hint: c.profile ?? "" } as IndexRow,
    competenciesHeader: `Competencies · ${comps.length}`,
    competencyRows: comps.map((e, index) => ({
      id: e.id ?? `c${index}`, index, label: e.label ?? "", hint: (e.text ?? "").replace(/\s+/g, " ").trim(),
    })) as (IndexRow & { index: number })[],
    canAddCompetency: comps.length < MAX_COMPETENCIES,
    experienceHeader: `Experience · ${plural((c.roles ?? []).length, "role")} + ${(c.optional_roles ?? []).length} optional`,
    roles: roles.map(({ r, chip }): IndexRow => {
      const bs = r.bullets ?? [];
      const always = bs.filter((b) => b.use !== "if_relevant").length;
      const maybe = bs.length - always;
      return {
        id: r.id,
        roleId: r.id,
        label: `${r.title} — ${companyOf(r.sub)}`,
        hint: maybe ? `${plural(always, "bullet")} + ${maybe} if relevant` : plural(always, "bullet"),
        chip,
      };
    }),
    more: [
      { id: "education", label: "Education", hint: eduOpt ? `${eduN} + ${eduOpt} optional` : `${eduN}` },
      { id: "languages", label: "Languages", hint: `${(c.languages ?? []).length}` },
      { id: "interests", label: "Interests", hint: `${(c.interests ?? []).length}` },
    ] as IndexRow[],
    notes: { id: "notes", label: "Notes for the agent", hint: notes } as IndexRow,
    contactNote:
      "The contact details on each CV (Swiss or French) are chosen automatically from the job's country.",
    contactProfile: {
      value: c.contact_profile,
      label: c.contact_profile === "FR" ? "French contact details" : "Swiss contact details",
      readOnly: true,
    },
  };
}
