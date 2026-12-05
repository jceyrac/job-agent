// Typed client over the read API. Types are generated from `api/openapi.json`
// (`openapi-typescript` → `./api-types`); `npm run check:api` fails CI when the
// committed types drift from the schema.

import type { components } from "./api-types";

export type FeedEnvelope = components["schemas"]["FeedEnvelope"];
export type FeedItem = components["schemas"]["FeedItem"];
export type JobDetailResponse = components["schemas"]["JobDetailResponse"];
export type MeResponse = components["schemas"]["MeResponse"];

const API_BASE = "/api";

export class UnauthorizedError extends Error {
  constructor() {
    super("unauthorized");
    this.name = "UnauthorizedError";
  }
}

// The generated fields are `unknown` (the API models use `Any`), so narrow to the
// concrete shape the UI renders. `FeedJob` is what the Feed and job page read.
export interface FeedJob {
  id: string;
  title: string | null;
  company: string | null;
  location: string | null;
  base_location: string | null;
  work_mode: string | null;
  geo_zone: string | null;
  company_size: string | null;
  contract_type: string | null;
  company_country: string | null;
  industry_sector: string | null;
  language_required: string | null;
  score: number | null;
  reason: string | null;
  summary: string | null;
  description: string | null;
  url: string | null;
  source: string | null;
  status: string | null;
  posted_date: string | null;
  first_seen: string | null;
}

// The fields shared by `FeedItem` (has score/reason) and `JobPrepare` (doesn't).
interface JobFields {
  id?: unknown;
  title?: unknown;
  company?: unknown;
  location?: unknown;
  base_location?: unknown;
  work_mode?: unknown;
  geo_zone?: unknown;
  company_size?: unknown;
  contract_type?: unknown;
  company_country?: unknown;
  industry_sector?: unknown;
  language_required?: unknown;
  score?: unknown;
  reason?: unknown;
  summary?: unknown;
  description?: unknown;
  url?: unknown;
  source?: unknown;
  status?: unknown;
  posted_date?: unknown;
  first_seen?: unknown;
}

function str(v: unknown): string | null {
  return typeof v === "string" && v.length > 0 ? v : null;
}

function num(v: unknown): number | null {
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}

export function toFeedJob(item: JobFields): FeedJob {
  return {
    id: str(item.id) ?? "",
    title: str(item.title),
    company: str(item.company),
    location: str(item.location),
    base_location: str(item.base_location),
    work_mode: str(item.work_mode),
    geo_zone: str(item.geo_zone),
    company_size: str(item.company_size),
    contract_type: str(item.contract_type),
    company_country: str(item.company_country),
    industry_sector: str(item.industry_sector),
    language_required: str(item.language_required),
    score: num(item.score),
    reason: str(item.reason),
    summary: str(item.summary),
    description: str(item.description),
    url: str(item.url),
    source: str(item.source),
    status: str(item.status),
    posted_date: str(item.posted_date),
    first_seen: str(item.first_seen),
  };
}

/** Build the feed URL. R0 shows only jobs not yet acted on (U1). */
export function feedUrl(opts: {
  limit: number;
  offset: number;
  status?: string;
}): string {
  const p = new URLSearchParams({
    limit: String(opts.limit),
    offset: String(opts.offset),
  });
  if (opts.status) p.set("status", opts.status);
  return `/v1/me/feed?${p.toString()}`;
}

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { Accept: "application/json" },
  });
  if (res.status === 401) throw new UnauthorizedError();
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as T;
}

export const api = {
  me: () => get<MeResponse>("/v1/me"),
  feed: (limit: number, offset: number) =>
    get<FeedEnvelope>(feedUrl({ limit, offset, status: "new" })),
  job: (id: string) => get<JobDetailResponse>(`/v1/me/jobs/${id}`),
};
