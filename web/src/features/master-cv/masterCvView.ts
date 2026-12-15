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

export function overviewModel(v: MasterVersion) {
  const c = v.content;
  const roles = [
    ...(c.roles ?? []).map((r) => ({ ...r, group: "always" as const })),
    ...(c.optional_roles ?? []).map((r) => ({ ...r, group: "optional" as const })),
  ].map((r) => ({
    id: r.id, title: r.title, dates: r.dates, sub: r.sub, group: r.group,
    bullets: (r.bullets ?? []).map((b, i) => ({ id: b.id ?? `new-${i}`, text: b.text, useLabel: useLabel(b.use) })),
  }));
  const education = [
    ...(c.education ?? []).map((e) => ({ ...e, useLabel: "Always" as const })),
    ...(c.optional_education ?? []).map((e) => ({ ...e, useLabel: "If relevant" as const })),
  ];
  return {
    versionLine: versionLine(v),
    title: c.title ?? "",
    profile: c.profile ?? "",
    competencies: c.competencies ?? [],
    competenciesCount: `${(c.competencies ?? []).length} of ${MAX_COMPETENCIES}`,
    roles,
    education,
    languages: c.languages ?? [],
    interests: c.interests ?? [],
    notes: c.notes ?? "",
    notesCollapsed: true,
    contactProfile: {
      value: c.contact_profile,
      label: c.contact_profile === "FR" ? "French contact details" : "Swiss contact details",
      readOnly: true,
    },
  };
}
