// The Feed filter state, encoded in the URL query string (FR-021).

export interface FilterState {
  postedWithin: number | null;
  workMode: string[];
  geoZone: string[];
  country: string[];
  companySize: string[];
  sector: string[];
  language: string[];
  contractType: string[];
  source: string[];
  monitoredOnly: boolean;
}

export const EMPTY_FILTER: FilterState = {
  postedWithin: null,
  workMode: [],
  geoZone: [],
  country: [],
  companySize: [],
  sector: [],
  language: [],
  contractType: [],
  source: [],
  monitoredOnly: false,
};

type MultiKey =
  | "workMode"
  | "geoZone"
  | "country"
  | "companySize"
  | "sector"
  | "language"
  | "contractType"
  | "source";

const MULTI_KEYS: [MultiKey, string][] = [
  ["workMode", "work_mode"],
  ["geoZone", "geo_zone"],
  ["country", "country"],
  ["companySize", "company_size"],
  ["sector", "sector"],
  ["language", "language"],
  ["contractType", "contract_type"],
  ["source", "source"],
];

export function encodeFilters(f: FilterState): URLSearchParams {
  const p = new URLSearchParams();
  if (f.postedWithin != null) p.set("posted", String(f.postedWithin));
  if (f.monitoredOnly) p.set("monitored", "1");
  for (const [key, name] of MULTI_KEYS) {
    for (const v of f[key] as string[]) p.append(name, v);
  }
  return p;
}

export function decodeFilters(p: URLSearchParams): FilterState {
  const out: FilterState = { ...EMPTY_FILTER };
  const posted = p.get("posted");
  if (posted && ["7", "14", "30"].includes(posted)) out.postedWithin = Number(posted);
  out.monitoredOnly = p.get("monitored") === "1";
  for (const [key, name] of MULTI_KEYS) {
    out[key] = p.getAll(name) as FilterState[typeof key];
  }
  return out;
}

/** Number of active facets (posted + monitored + each multi facet with a value). */
export function activeCount(f: FilterState): number {
  let n = 0;
  if (f.postedWithin != null) n++;
  if (f.monitoredOnly) n++;
  for (const [key] of MULTI_KEYS) {
    if ((f[key] as string[]).length > 0) n++;
  }
  return n;
}
