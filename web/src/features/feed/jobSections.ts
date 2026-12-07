// The job page's structured-sections contract (spec 050, ux-lead U1/U2/U3).

export const SECTION_ORDER = [
  "responsibilities",
  "requirements",
  "nice_to_have",
  "benefits",
  "about_the_role",
  "about_the_company",
  "other",
] as const;

export type SectionKey = (typeof SECTION_ORDER)[number];

// Only Responsibilities and Requirements open by default; the rest collapse (U1).
export const OPEN_BY_DEFAULT: ReadonlySet<SectionKey> = new Set([
  "responsibilities",
  "requirements",
]);

export const SECTION_LABELS: Record<SectionKey, string> = {
  responsibilities: "Responsibilities",
  requirements: "Requirements",
  nice_to_have: "Nice to have",
  benefits: "Benefits",
  about_the_role: "About the role",
  about_the_company: "About the company",
  other: "Other",
};

export function isOpenByDefault(key: SectionKey): boolean {
  return OPEN_BY_DEFAULT.has(key);
}

// The present sections, in the fixed reading order.
export function presentSections(
  sections: Record<string, string> | null | undefined,
): SectionKey[] {
  if (!sections) return [];
  return SECTION_ORDER.filter((k) => Boolean(sections[k]));
}

// Key-facts row (spec 050, P2).
export const FACT_ORDER = [
  "salary_range",
  "languages",
  "seniority",
  "contract_type",
  "onsite_remote",
  "start_date",
] as const;

export const FACT_LABELS: Record<string, string> = {
  salary_range: "Salary",
  languages: "Languages",
  seniority: "Seniority",
  contract_type: "Contract",
  onsite_remote: "Workplace",
  start_date: "Start",
};

// A fact value → display string (languages are a list).
export function factText(value: unknown): string {
  if (Array.isArray(value)) return value.join(", ");
  return String(value);
}
