# Research — spec 058 (Applications part 2: timeline + batch)

Read from `main` at `a6fd573`. File and line references are to that tree.

## R1. The Applications list is the feed, not `/v1/me/applications` (deviation from FR-004)

- `web/src/features/applications/ApplicationsPage.tsx` builds every tab from `GET /v1/feed?status=...` (tabs today: To prepare = queued/ready, Sent = applied, In process = interviewing/offer, Closed). `GET /v1/me/applications` (`api/routers/me.py:208`) returns rows of `job_applications` (CV analysis/cover letter rows, plus jobs with a preparation run) and is used only for the preparation badge.
- A job the PO marked "applied" without preparing a CV in the app has no `job_applications` row, and that is the month-end case. Filters on `/v1/me/applications` would miss exactly those jobs.
- **Decision**: leave `/v1/me/applications` untouched (SC-004) and add a read endpoint `GET /v1/me/applications/tracking` over `job_tracking` + `interactions`. It returns the tracked jobs with `applied_at` and `last_news_at` and supports the FR-004 filters and sort. FR-004's wording ("`GET /v1/me/applications` gains filters") is superseded by this; the behaviour asked for is identical. Flagged to the CTO and the PO.
- The mockups show three tabs (To prepare, Sent, Closed): the former "In process" statuses join Sent. To prepare and Closed keep using the feed.

## R2. What the existing events path already does (reuse, don't rewrite)

- `JobStorage.record_lifecycle_event` (`core/storage.py:3160`) is the single write path: one transaction writes the `interactions` row, a `status_history` row when the status changes, and `job_tracking`. It enforces the FR-001 transition table, the event/status implication, and `_validate_lifecycle_date` (future dates refused except interviews; an event before the application date refused; an interview after the terminal event refused). A same-status event is accepted as a back-dated event without flipping state.
- `update_lifecycle_event` (date, notes) and `delete_lifecycle_event`, then `reconcile_lifecycle_status` (derives the stage from the remaining events and fixes `job_tracking`, with a `status_history` row) are already wired to `PATCH`/`DELETE /v1/me/jobs/{id}/events/{event_id}` (`api/routers/me.py:459-490`). FR-003 (status follows the timeline) therefore exists; this spec adds the missing delete test.
- Allowed transitions (`_LIFECYCLE_TRANSITIONS`): applied to interviewing/offer/rejected/withdrawn; interviewing to interviewing/offer/rejected/withdrawn; offer to withdrawn/rejected; closed statuses to nothing. The batch outcomes are filtered through this table, which is where "skipped with the reason" comes from.
- Single undo: `set_status_with_undo` / `undo_status_change` (`core/storage.py:2977-3060`) verify the history row is the newest and the job is unchanged, with a 10-minute age limit (`_older_than`). Lifecycle writes (`PUT /status` for applied/interviewing/...) return no undo payload today, so the batch needs its own bookkeeping.

## R3. Interview type and round (open point 2, FR-002)

Two nullable columns on `interactions`: `interview_type TEXT` (`phone`|`video`|`onsite`) and `interview_round INTEGER` (>= 1). Added the way `notes/source/source_ref` were (`_migrate_application_lifecycle`, PRAGMA check + `ALTER TABLE ADD COLUMN`, idempotent) and also in the `CREATE TABLE`. Existing rows stay NULL; Streamlit keeps deriving the round by counting (`tracker_views/job_detail.py:57`) when the column is NULL. Allowed only on `interview` events (422 otherwise). The prod DB gets the columns through `deploy.sh`'s storage init at the PO's deploy go: additive, no agent write.

## R4. "Checked, no news" (open point 3, FR-008)

A lifecycle event type `checked`: never status-bearing, no outcome, direction `none`. A new `record_checked_mark(job_id, occurred_at, notes)` writes only the `interactions` row (same date validation: not in the future, not before the application date). `get_lifecycle_events` includes it (so the timeline shows it and `last_news_at` counts it); `get_lifecycle_summary` and `reconcile_lifecycle_status` ignore it for stage. `LifecycleEventType` and `InteractionType` gain `checked` (additive enum value). Readers of `interactions.type` outside the lifecycle (company and contact interaction lists in Streamlit and the web) must tolerate an unknown type: audited by a test (T020).

## R5. Batch endpoint and undo (open point 1, FR-006, FR-007)

- `POST /v1/me/applications/batch-status` (scope `write:me`): body `{outcome, occurred_at (default date, required), notes?, items:[{job_id, occurred_at?}]}`, at most 100 items. Per job it calls the single-job path (`record_lifecycle_event`, or `record_checked_mark` for No change): one transaction per job, a failure of one job never rolls back another, and the response lists each job as `updated` or `skipped` with a reason (not allowed from its status, date in the future, date before the application date, job not found).
- Bookkeeping for Undo in two new user-space tables, `status_batches(id, user_id, outcome, created_at, undone_at)` and `status_batch_items(batch_id, job_id, history_id, interaction_id, prev_status, prev_notes, prev_changed_at, had_row, new_status)`. **Revised after the CTO review (C2): the item row is written in the same transaction as the job's change and event** (a `batch_id` kwarg on `record_lifecycle_event` / `record_checked_mark`), so a job is never updated without its undo record.
- `POST /v1/me/applications/batches/{batch_id}/undo`: only the user's newest non-undone batch, within 60 minutes (assumed; "until the PO leaves the screen or starts another batch" is enforced client-side as well). Per item it reuses `undo_status_change` (which verifies the history row is still the newest and the status unchanged; I add an optional `max_age_seconds`, default unchanged at 600) and deletes the batch's event; an item whose job changed elsewhere is reported `skipped: changed since` and the others are restored. Status-unchanged items (a back-dated interview on an already interviewing job, a checked mark) carry no history row: their undo deletes just the event.
- Alternative rejected: the front looping over `PUT /status` + `POST /events`: no batch id, no server-side Undo, partial failures invisible, 40+ requests.

## R6. Filters (FR-004, FR-005)

`GET /v1/me/applications/tracking?status=&applied_from=&applied_to=&last_news_before=&sort=&limit=&offset=`. `applied_at` = date of the earliest `application_submitted` event, else the date of the first `applied` row of `status_history`, else NULL. `last_news_at` = newest `occurred_at` among lifecycle events (including `checked`), else `applied_at`. `last_news_before` is a date (the front turns "older than 30 days" into a date, so the server needs no clock rule); rows with NULL `last_news_at` match it. `sort=last_news` = oldest first (NULLs first). Filtering and ordering in Python over one SQL read (the user has tens of applications), the way the feed does. Counts for "Show N" use the same endpoint with `limit=1` (the envelope's `total`).

## R7. Dates (FR-009)

Required everywhere; the front never prefills today; a per-row date overrides the default. Server rules are the existing `_validate_lifecycle_date` ones, surfaced per job in the batch (skip reason) and as 422 on the single endpoints.

## R8. Front structure

Tab model change in `ApplicationsPage.tsx` (Sent = applied+interviewing+offer from the tracking endpoint); new pieces under `web/src/features/applications/` (filter sheet reusing the Feed `FilterSheet` pattern, chips, select mode with a bottom bar, update sheet, done bar with Undo, desktop table with side panel) and `web/src/features/job/` (timeline list, event sheet). Pure models (filter state to query, draft event to API body, batch request builder, skip-reason text) are separate files with vitest tests. The "CV approved" line on the mockup timeline is the 054 preparation version, shown read-only next to the lifecycle events, not a lifecycle event.

## R9. Assumed defaults to confirm

1. Undo window 60 minutes, newest batch only.
2. Batch limit 100 jobs.
3. The new endpoint instead of extending `/v1/me/applications` (R1).
4. "No change" shows on the timeline as "Checked, no news" and resets the 14/30/60-day "no news" clock.
