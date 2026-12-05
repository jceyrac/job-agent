// Thin typed client over the read API. The front is served on the same origin as
// the API (API under `/api`), so no CORS and no absolute base URL.

const API_BASE = "/api";

export class UnauthorizedError extends Error {
  constructor() {
    super("unauthorized");
    this.name = "UnauthorizedError";
  }
}

export interface MeUser {
  id: string;
  display_name: string;
  active_profile_id: string | null;
  onboarding_completed_at: string | null;
}

export interface MeResponse {
  user: MeUser | null;
  active_profile_id: string | null;
  profiles: unknown[];
}

export interface FeedJob {
  id: string;
  title: string;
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

export interface FeedResponse {
  items: FeedJob[];
  total: number;
  limit: number;
  offset: number;
}

export interface JobDetailResponse {
  job: FeedJob;
  scores: unknown[];
  lifecycle: Record<string, unknown> | null;
  events: unknown[];
  application: unknown;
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
    get<FeedResponse>(`/v1/me/feed?limit=${limit}&offset=${offset}`),
  job: (id: string) => get<JobDetailResponse>(`/v1/me/jobs/${id}`),
};
