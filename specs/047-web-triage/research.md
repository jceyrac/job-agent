# Research — Web triage (047)

Resolves the four design questions the spec left open (Context "Gaps" + FR-016) and the Feed-filter design. Each entry is a decision, not a placeholder.

## D1 — Allowed next statuses per job (Gap 1)

- **Decision**: add `JobStorage.allowed_next_statuses(status) -> list[Transition]` in `core/`, as the **single source of truth** for the full graph (lifecycle *and* plain transitions), and expose it via `GET /v1/me/jobs/{id}/next-statuses`. Each `Transition` carries `{status, kind: "lifecycle"|"plain", requires_date, requires_reason, label}`.
- **Rationale**: today the graph is split — `_LIFECYCLE_TRANSITIONS` covers lifecycle moves through `record_lifecycle_event`, while plain moves (`queued`, `archived`, `expired`, re-open to `new`) go through `set_status` with no check. The web app must not re-derive any of it (Principle IV); the server returns exactly what's allowed and the UI renders it.
- **Alternatives considered**: (a) hard-code the graph in `web/` — rejected, duplicates business logic and can diverge from the tracker; (b) return only `_LIFECYCLE_TRANSITIONS` — rejected, incomplete (no archive/queue/re-open); (c) a separate `transitions` table — rejected, the graph is code, not data (deterministic, versioned in git).

### Proposed graph (v1, to be confirmed by cto/PO review)

| current | allowed next |
|---|---|
| `new` | `queued` (To prepare), `applied` (date), `archived` (reason) |
| `queued` | `applied` (date), `archived` (reason) |
| `ready` | `applied` (date), `archived` (reason) |
| `applied` | `interviewing`, `offer`, `rejected`, `withdrawn` (dates), `archived` |
| `interviewing` | `offer`, `rejected`, `withdrawn` (dates), `archived` |
| `offer` | `rejected`, `withdrawn` (dates), `archived` |
| `rejected` | `new` (re-open), `archived` |
| `withdrawn` | `new` (re-open), `archived` |
| `archived` | `new` (un-archive) |
| `expired` | `new` (re-open), `archived` |

Lifecycle rows map to `record_lifecycle_event` (date required); plain rows map to `set_status` (archive carries the reason note). The write path must **enforce** this graph on the plain rows too (today `set_status` is unchecked), closing the "transition guard is lifecycle-only" gap.

## D2 — Note-only save (Gap 2)

- **Decision**: `JobStorage.set_note(job_id, note)` in `core/` (UPDATE `job_tracking.notes` only — no status write, no `status_history` row, no `_auto_log_status_interaction`), exposed as `PUT /v1/me/jobs/{id}/note` (`write:me`, body `{note}`).
- **Rationale**: FR-009 requires saving a note without changing status and without adding a history entry; the current `set_status(notes=…)` couples note and status and writes history when status changes.
- **Alternatives considered**: (a) reuse `set_status` with the same status — rejected, it writes a history row and re-runs the status interaction log; (b) a `PATCH /v1/me/jobs/{id}` generic field updater — rejected, too broad; the note is the only field R1 mutates outside status.

## D3 — Listing several statuses at once (Gap 3)

- **Decision**: extend `GET /v1/me/feed` so `status` accepts **multiple** values (repeated query param `?status=queued&status=ready`, and a comma form accepted for convenience), matching any of them.
- **Rationale**: the Applications tab (US3) lists exactly the union of a bucket's statuses, server-side; the current single-`status` filter can't do it.
- **Alternatives considered**: (a) a dedicated `/applications` endpoint per bucket — rejected, it duplicates the feed's paging/count logic; (b) client-side merge of four single-status calls — rejected, wrong ordering and counts.

## D4 — Undo without extra history rows (E3 lesson)

- **Decision**: Undo is a **server-side revert** of a *specific* action, scoped to the one-tap plain moves (`queued`, `archived`). The status write returns a `previous` payload (`status`, `note`) plus the `history_id` of the `status_history` row it just created; `POST /v1/me/jobs/{id}/undo` with that payload **deletes that row** and restores `status`/`note`. If a *newer* `status_history` row exists (the job changed elsewhere), Undo is refused (409) — it never overwrites a concurrent change (FR-004, edge case).
- **Rationale**: this is the E3 lesson inverted — a completed archive-then-undo leaves **zero** net `status_history` rows (the one the action wrote is removed, no new one is added), so the month-end batch and the applications report don't accumulate phantom transitions. No schema change (no `undone` flag column).
- **Alternatives considered**: (a) client sends "previous status" and re-`set_status` — rejected, adds a second history row (the exact E3 bug); (b) an `undone_at` soft-delete column — rejected, needs a migration (violates XI); (c) a full history journal with tombstones — overkill for R1.
- **Scope note**: lifecycle moves (`applied`…`withdrawn`) are date-confirmed, multi-step and **not** undoable in R1; Undo covers only the one-tap Feed/job-page actions, matching FR-003.

## D5 — Does R1 need its own flag? (FR-016)

- **Decision**: yes — a **sub-flag `web_actions_enabled`** (config key, default `off`, read per-request like `web_front_enabled`). It gates the **write UI** in `web/` (action bar, swipe, note editor, undo); the read-only Feed/filter/Applications/job-page stay usable. The API write endpoints are **not** flag-gated — they are the shared spec-042 endpoints the tracker also uses; the flag is a front-rollback, not an auth change.
- **Rationale**: rolling back only the actions (keep the read-only Feed) is finer-grained and cheaper than `web_front_enabled` off, which kills the whole front. Default-off preserves XI (no new path live until flipped on at release).
- **Alternatives considered**: (a) reuse `web_front_enabled` — rejected, too coarse (loses the Feed to disable the writes); (b) gate the API write endpoints too — rejected, would break the tracker's writes which share those endpoints.

## D6 — Feed filters (Story 6, FR-017–FR-022)

- **Decision**: filtering is **server-side** in `core/`. Extend `GET /v1/me/feed` with facets, each **OR-within / AND-across** (FR-018):
  - `posted_within` ∈ `{7, 14, 30}` (or `any`), computed from `posted_date` (fallback `first_seen`).
  - multi-value facets: `work_mode`, `geo_zone`, `country` (=`company_country`), `company_size`, `sector` (=`industry_sector`), `language` (=`language_required`), `contract_type`, `source`.
  - `monitored_only` (boolean) — company is monitored by this user.
  - `status` (multi, per D3) and `min_score` (existing) continue to combine.
- **Rationale**: with 2,200+ `new` jobs the filter must run over the whole set and produce an **exact** count (FR-020), not a per-page estimate — so it cannot live in the browser. It belongs in `core/` (shared by any client, deterministic, Principle IV).
- **Alternatives considered**: (a) client-side filter over loaded pages — rejected (FR-020: whole Feed + exact count); (b) a generic `q=` query DSL — rejected, over-engineered and not needed for fixed facets.

## D7 — Filter values endpoint ("Unknown" included)

- **Decision**: `GET /v1/me/feed/facets` returns, for each facet, the **distinct values present in the data with counts**, plus an explicit `"Unknown"` bucket for null/empty/`"unknown"` values. Labels match the Feed badges (`label()` from R0). Selecting `"Unknown"` matches the unknown-valued jobs; leaving the facet unset includes them (Principle IX — never silently dropped).
- **Rationale**: FR-019 requires each filter to offer only values that exist (with "Unknown"), and the UI must not hard-code a list that drifts from the data.
- **Alternatives considered**: (a) hard-code the value lists in `web/` — rejected, drifts and drops unknowns; (b) derive from the first feed page — rejected, incomplete.

## D8 — Filter state persistence (FR-021)

- **Decision**: active filters live in the **URL query string** (encoded), not in the DB or `localStorage`; the Feed reads them on mount and writes them on change (replace, not push, so back exits the sheet). The job page's back link preserves them.
- **Rationale**: FR-021 wants filters to survive reload/share/back without a database key; the URL is the natural, shareable home.
- **Alternatives considered**: (a) `localStorage` — rejected, not shareable, survives only per device; (b) a DB config key — rejected, adds a write and is not a link.
