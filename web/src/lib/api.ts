// Typed client over the read API. Types are generated from `api/openapi.json`
// (`openapi-typescript` → `./api-types`); `npm run check:api` fails CI when the
// committed types drift from the schema.

import type { components } from "./api-types";
import type { MasterContent, MasterVersion } from "../features/master-cv/masterCvView";
import { interpretSave, saveBody, type SaveOutcome } from "../features/master-cv/roleEditor";

export type FeedEnvelope = components["schemas"]["FeedEnvelope"];
export type FeedItem = components["schemas"]["FeedItem"];
export type JobDetailResponse = components["schemas"]["JobDetailResponse"];
export type MeResponse = components["schemas"]["MeResponse"];
export type MasterCVVersionList = components["schemas"]["MasterCVVersionList"];
export type Preparation = components["schemas"]["Preparation"];
export type PreparationRun = components["schemas"]["Run"];
export type ApplicationRow = components["schemas"]["ApplicationRow"];
export type TrackedApplication = components["schemas"]["TrackedApplication"];
export type TrackedEnvelope = components["schemas"]["TrackedApplicationEnvelope"];
export type BatchStatusBody = components["schemas"]["BatchStatusRequest"];
export type BatchStatusResult = components["schemas"]["BatchStatusResponse"];
export type BatchUndoResult = components["schemas"]["BatchUndoResponse"];

// Starting a preparation: 202/200 give the run; a 409 carries a plain-words reason (spec 054).
export type PrepareOutcome =
  | { ok: true; run: PreparationRun; alreadyRunning: boolean }
  | { ok: false; message: string };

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
  notes: string | null;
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
  notes?: unknown;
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
    notes: str(item.notes),
    posted_date: str(item.posted_date),
    first_seen: str(item.first_seen),
  };
}

/** Build the feed URL. The Feed is status=new only; the Applications tab passes its own statuses. */
export interface FeedQuery {
  status?: string[];
  minScore?: number;
  postedWithin?: number | null;
  workMode?: string[];
  geoZone?: string[];
  country?: string[];
  companySize?: string[];
  sector?: string[];
  language?: string[];
  contractType?: string[];
  source?: string[];
  monitoredOnly?: boolean;
}

export function feedUrl(opts: { limit: number; offset: number } & FeedQuery): string {
  const p = new URLSearchParams({
    limit: String(opts.limit),
    offset: String(opts.offset),
  });
  for (const s of opts.status ?? []) p.append("status", s);
  if (opts.minScore != null) p.set("min_score", String(opts.minScore));
  if (opts.postedWithin != null) p.set("posted_within", String(opts.postedWithin));
  if (opts.monitoredOnly) p.set("monitored_only", "true");
  const multi: [string, string[] | undefined][] = [
    ["work_mode", opts.workMode],
    ["geo_zone", opts.geoZone],
    ["country", opts.country],
    ["company_size", opts.companySize],
    ["sector", opts.sector],
    ["language", opts.language],
    ["contract_type", opts.contractType],
    ["source", opts.source],
  ];
  for (const [name, vals] of multi) {
    for (const v of vals ?? []) p.append(name, v);
  }
  return `/v1/me/feed?${p.toString()}`;
}

export interface FacetValue {
  value: string;
  count: number;
}

export type FacetEnvelope = { facets: Record<string, FacetValue[]> };

// ── Web triage (spec 047) — narrowed types for the write path ──────────────

export interface Transition {
  status: string;
  kind: string;
  requires_date: boolean;
  requires_reason: boolean;
  label: string;
}

export interface NextStatuses {
  current_status: string;
  allowed: Transition[];
}

export interface UndoPayload {
  history_id: number | null;
  interaction_id: number | null;
  previous: {
    status: string;
    notes: string | null;
    had_row: boolean;
    changed_at: string | null;
  };
}

export interface StatusChange {
  status: string;
  notes: string | null;
  undo: UndoPayload | null;
}

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { Accept: "application/json" },
  });
  if (res.status === 401) throw new UnauthorizedError();
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as T;
}

async function send<T>(method: string, path: string, body: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(body),
  });
  if (res.status === 401) throw new UnauthorizedError();
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as T;
}

export type WriteOutcome = { ok: true } | { ok: false; message: string };

async function sendOutcome(method: string, path: string, body: object): Promise<WriteOutcome> {
  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(body),
  });
  if (res.status === 401) throw new UnauthorizedError();
  if (res.ok) return { ok: true };
  let message = "";
  try {
    const j = (await res.json()) as { message?: unknown };
    if (res.status === 422 && typeof j.message === "string") message = j.message;
  } catch { message = ""; }
  return { ok: false, message: message || "Couldn't save. Nothing was changed, try again." };
}

async function postJson(path: string, body: unknown): Promise<{ status: number; body: unknown }> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(body),
  });
  if (res.status === 401) throw new UnauthorizedError();
  let parsed: unknown = null;
  try { parsed = await res.json(); } catch { parsed = null; }
  return { status: res.status, body: parsed };
}

// 404 means "nothing there yet" (the master CV before its import): null, not an error.
async function getOrNull<T>(path: string): Promise<T | null> {
  const res = await fetch(`${API_BASE}${path}`, { headers: { Accept: "application/json" } });
  if (res.status === 401) throw new UnauthorizedError();
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as T;
}

export const api = {
  me: () => get<MeResponse>("/v1/me"),
  masterCv: () => getOrNull<MasterVersion>("/v1/me/master-cv"),
  masterCvVersions: () => get<MasterCVVersionList>("/v1/me/master-cv/versions"),
  // Whole-document save based on a version. 409/422 are outcomes, not exceptions (spec 052).
  saveMasterCv: async (basedOn: number, content: MasterContent): Promise<SaveOutcome> => {
    const res = await fetch(`${API_BASE}/v1/me/master-cv`, {
      method: "PUT",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(saveBody(basedOn, content)),
    });
    if (res.status === 401) throw new UnauthorizedError();
    let body: unknown = null;
    try { body = await res.json(); } catch { body = null; }
    return interpretSave(res.status, body);
  },
  feed: (limit: number, offset: number, query?: FeedQuery) =>
    get<FeedEnvelope>(feedUrl({ limit, offset, status: ["new"], ...query })),
  feedFacets: (query?: FeedQuery) =>
    get<FacetEnvelope>(`/v1/me/feed/facets?${_facetQuery(query)}`),
  job: (id: string) => get<JobDetailResponse>(`/v1/me/jobs/${id}`),
  nextStatuses: (id: string) => get<NextStatuses>(`/v1/me/jobs/${id}/next-statuses`),
  setStatus: (id: string, status: string, occurredAt?: string, notes?: string) =>
    send<StatusChange>("PUT", `/v1/me/jobs/${id}/status`, {
      status,
      occurred_at: occurredAt ?? null,
      notes: notes ?? null,
    }),
  undo: (id: string, undo: UndoPayload) =>
    send<{ status: string }>("POST", `/v1/me/jobs/${id}/undo`, undo),
  applications: () => get<{ items: ApplicationRow[] }>("/v1/me/applications?limit=500"),
  // Spec 058: tracked applications with their dates, and the batch status update with its one Undo.
  trackedApplications: (query: string, limit = 500, offset = 0) =>
    get<TrackedEnvelope>(`/v1/me/applications/tracking?${query}&limit=${limit}&offset=${offset}`),
  batchStatus: (body: BatchStatusBody) =>
    send<BatchStatusResult>("POST", "/v1/me/applications/batch-status", body),
  undoBatch: async (batchId: string): Promise<{ status: number; body: BatchUndoResult | null }> => {
    const r = await postJson(`/v1/me/applications/batches/${encodeURIComponent(batchId)}/undo`, {});
    return { status: r.status, body: r.status === 200 ? (r.body as BatchUndoResult) : null };
  },
  // A refusal (422) carries the API's reason in plain words: shown as is, never replaced by a guess.
  addEvent: (id: string, body: object) => sendOutcome("POST", `/v1/me/jobs/${id}/events`, body),
  editEvent: (id: string, eventId: number, body: object) =>
    sendOutcome("PATCH", `/v1/me/jobs/${id}/events/${eventId}`, body),
  deleteEvent: async (id: string, eventId: number): Promise<void> => {
    const res = await fetch(`${API_BASE}/v1/me/jobs/${id}/events/${eventId}`, { method: "DELETE" });
    if (res.status === 401) throw new UnauthorizedError();
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
  },
  preparation: (id: string) => get<Preparation>(`/v1/me/jobs/${id}/preparation`),
  prepare: async (id: string, directions: string): Promise<PrepareOutcome> => {
    const res = await fetch(`${API_BASE}/v1/me/jobs/${id}/prepare`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ directions }),
    });
    if (res.status === 401) throw new UnauthorizedError();
    let body: { run?: PreparationRun; already_running?: boolean; message?: string } = {};
    try { body = await res.json(); } catch { body = {}; }
    if ((res.status === 200 || res.status === 202) && body.run) {
      return { ok: true, run: body.run, alreadyRunning: body.already_running === true };
    }
    return { ok: false, message: body.message || "Couldn't start the preparation. Try again." };
  },
  // Decisions and retry: 409 already_decided and 422 are outcomes, not exceptions (spec 054).
  decide: async (id: string, body: Record<string, unknown>): Promise<{ status: number; body: unknown }> =>
    postJson(`/v1/me/jobs/${id}/preparation/decision`, body),
  retryPreparation: async (id: string): Promise<{ status: number; body: unknown }> =>
    postJson(`/v1/me/jobs/${id}/preparation/retry`, {}),
  keepFinding: async (id: string, n: number, findingId: string): Promise<{ status: number; body: unknown }> =>
    postJson(`/v1/me/jobs/${id}/versions/${n}/findings/keep`, { finding_id: findingId }),
  versionDetail: (id: string, n: number) =>
    get<components["schemas"]["VersionDetail"]>(`/v1/me/jobs/${id}/versions/${n}`),
  setNote: (id: string, note: string) =>
    send<{ notes: string | null }>("PUT", `/v1/me/jobs/${id}/note`, { note }),
};

function _facetQuery(query?: FeedQuery): string {
  const p = new URLSearchParams();
  for (const s of query?.status ?? []) p.append("status", s);
  if (query?.minScore != null) p.set("min_score", String(query.minScore));
  if (query?.postedWithin != null) p.set("posted_within", String(query.postedWithin));
  if (query?.monitoredOnly) p.set("monitored_only", "true");
  const multi: [string, string[] | undefined][] = [
    ["work_mode", query?.workMode],
    ["geo_zone", query?.geoZone],
    ["country", query?.country],
    ["company_size", query?.companySize],
    ["sector", query?.sector],
    ["language", query?.language],
    ["contract_type", query?.contractType],
    ["source", query?.source],
  ];
  for (const [name, vals] of multi) {
    for (const v of vals ?? []) p.append(name, v);
  }
  return p.toString();
}
