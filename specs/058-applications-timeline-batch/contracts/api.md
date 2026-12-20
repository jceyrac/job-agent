# API contract changes — spec 058 (additive only)

Scopes: reads `read:me`, writes `write:me`. `api/openapi.json` and `web/src/lib/api-types.d.ts` regenerated in the same commit. No existing field, path or status code changes meaning.

## Changed (additive fields)

- `LifecycleEvent` response: `+ interview_type: str | null`, `+ interview_round: int | null`.
- `POST /v1/me/jobs/{id}/events` body `LifecycleEventCreate`: `+ interview_type?`, `+ interview_round?` (only with `event = interview`, else 422); `event` accepts the new value `checked` (then `new_status` must equal the job's current status, nothing else changes; 422 otherwise).
- `PATCH /v1/me/jobs/{id}/events/{event_id}` body `LifecycleEventUpdate`: `+ interview_type?`, `+ interview_round?` (the "provide at least one field" rule counts them).
- Enums `LifecycleEventType` and `InteractionType`: `+ checked`.

## New: `GET /v1/me/applications/tracking`

Query: `status` (repeatable; default applied, interviewing, offer), `applied_from`, `applied_to` (dates, inclusive), `last_news_before` (date, exclusive), `sort` (`last_news` oldest first, default; `applied`), `limit` (1-500, default 100), `offset`.
Response `TrackedApplicationEnvelope {items[], total, limit, offset}`; item `{job_id, title, company, location, status, status_changed_at, applied_at, last_news_at, interview_round}`. Invalid date: 422.

## New: `POST /v1/me/applications/batch-status`

Body `{outcome: interviewing|offer|rejected|no_reply|withdrawn|no_change, occurred_at: "YYYY-MM-DD" (required), notes?: str, items: [{job_id, occurred_at?}] (1-100)}`.
Response `{batch_id, outcome, results: [{job_id, result: updated|skipped, reason?, new_status?}], updated: int, skipped: int, undo_until: iso}`. 422 when the date is missing/invalid or items is empty/over 100 (nothing written). Per job one transaction; a skipped job leaves no trace except the audit row.

## New: `POST /v1/me/applications/batches/{batch_id}/undo`

Response `{batch_id, restored: int, skipped: [{job_id, reason}]}`. 404 unknown or not the user's batch; 409 when it is not the user's newest non-undone batch, was already undone, or is older than 60 minutes.

## Not changed

`GET /v1/me/applications` (054), `GET /v1/feed`, `PUT /v1/me/jobs/{id}/status`, `POST /v1/me/jobs/{id}/undo`, the preparation endpoints.
