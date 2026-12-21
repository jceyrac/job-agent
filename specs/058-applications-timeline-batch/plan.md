# Implementation Plan: Applications part 2, editable timeline and batch update (spec 058)

**Branch**: `058-applications-timeline-batch` (worktree `/Users/jeanclaudevd/AI-Suite/job_agent-058`, from `main` at `a6fd573`) | **Date**: 2026-12-20 | **Spec**: `specs/058-applications-timeline-batch/spec.md`
**Mockups**: approved 2026-12-20 (`mockups/`, rules in its README).

## Summary

Move the last everyday Streamlit task to `web/`: edit an application's timeline (date, notes, delete, add a past event, interview type and round) and update many applications at once (filter, select, one outcome, one required date, per-row overrides, one Undo). The backend already has the lifecycle write path and the event endpoints; this spec adds two nullable columns on `interactions`, a `checked` event type, a tracking read endpoint with the filters, a batch endpoint with server-side Undo (two new tables), and the web screens. All API changes are additive.

**Reviews 2026-12-20: CTO APPROVED with C1-C6, evals PASS with E1-E3, the PO confirmed the 60-minute undo window (newest batch only); see the last section.** **Open points, answered with the spec's recommendations**: (1) a batch endpoint, (2) two nullable columns `interview_type` / `interview_round` on `interactions`, (3) a `checked` lifecycle event type. **One deviation from the spec wording, flagged**: the filters go on a new `GET /v1/me/applications/tracking`, not on `GET /v1/me/applications`, because the latter lists CV-preparation rows and misses jobs marked applied without a prepared CV (research R1).

## Technical Context

**Language/Version**: Python 3.11 (api, core); TypeScript/React/Vite (`web/`). **Dependencies**: none new.
**Storage**: SQLite via `JobStorage` only (no SQL in `api/`, guard test). Two nullable columns on `interactions`; two new tables `status_batches`, `status_batch_items`; all additive and created by the image's storage init at deploy (no agent write to prod).
**Testing**: `ruff check .`, `python -m pytest tests/` (storage in-memory/tmp DB, API contract/auth/isolation), OpenAPI snapshot, web typecheck/lint/vitest/build.
**Target**: verva (Docker Compose); web served at `/`; phone first, desktop table at wide widths.
**Constraints**: dates required and never prefilled; per-job atomicity; Undo exact; no change to the Feed, the CV flow (054) or other tabs without filters (SC-004); tokens only, 44 px targets, focus trap and Escape on sheets.
**Unknowns**: none left (research R1-R9).

## Grounding in the real code

- `core/storage.py:3160` `record_lifecycle_event` (single write path, transition table, date validation); `:3376` `update_lifecycle_event`; `:3416` `delete_lifecycle_event`; `:3435` `reconcile_lifecycle_status`; `:3263` `get_lifecycle_events` (type whitelist); `:2977-3060` single-job undo; `:1370` `_migrate_application_lifecycle` (column migration pattern); `:489` `interactions` table.
- `api/routers/me.py:318-500` status, next-statuses, undo, events endpoints; `:208` `/applications` (CV rows, unchanged); `:85` `/feed`.
- `api/schemas.py:37-120` event types and request models; `:597` `LifecycleEvent`.
- `web/src/features/applications/ApplicationsPage.tsx` (tabs from `api.feed`), `web/src/features/feed/FilterSheet.tsx` (pattern to reuse), `web/src/features/feed/JobPage.tsx:306-330` (read-only timeline), `web/src/features/job/ActionBar.tsx` + `actionBarModel.ts` (status change bar).
- Tests to extend: `tests/test_storage.py`, `tests/test_api_contract.py`, `tests/test_api_auth.py`, `tests/test_api_guard.py`, `tests/test_isolation.py`, `tests/test_schema_drift.py:74,369` (table sets), `tests/test_api_openapi.py`.

## Constitution Check (v2.1.3)

- **X. Catalogue partagé / espace utilisateur: PASS.** Everything is user space: `interactions` rows, the two new tables carry `user_id`, every query filters by it; an isolation test proves another user's jobs are "not found" in a batch. No user-dependent data lands on `jobs` or `companies`.
- **XI. Migration progressive: PASS.** Additive columns and tables with `IF NOT EXISTS`/PRAGMA guards, additive enum value and fields with defaults; existing endpoints keep their behaviour; Streamlit keeps working (it derives the interview round when the column is NULL and tolerates the new type, test T020). Migration-checklist entry added.
- **VII. Sécurité d'abord: PASS.** New writes need `write:me`; no secret, no new external call; undo verifies server-side that the job is unchanged.
- **IV / IX. No LLM in this path: PASS.** The outcome-to-status mapping is deterministic code.
- **I / II / III / VIII. Not engaged** (no scraper, no scope, no improvement path, no user seam change).
- **V. Surgical edits to named files only: PASS**, with the "never modify" files touched because the spec concerns them: `core/storage.py` (schema, lifecycle, batch). Streamlit files untouched.
- **UI rule (CLAUDE.md)**: mockups approved by the PO on 2026-12-20; the front implements the boards, nothing else.

## Design (decisions in research.md; entities in data-model.md; contract in contracts/api.md)

1. **Storage** (`core/storage.py`): columns + migration (R3); `record_checked_mark` and the `checked` type (R4); `update_lifecycle_event` accepts type/round; `get_lifecycle_events` returns the new fields and `checked`; `get_tracked_applications` (R6); `apply_status_batch` and `undo_status_batch` with the two tables (R5); `undo_status_change(max_age_seconds=600)` default unchanged.
2. **API** (`api/schemas.py`, `api/routers/me.py`): additive fields on the event models; the tracking endpoint; the batch and batch-undo endpoints; `log_write` on writes.
3. **Web**: pure models first (filter state to query, preset dates, batch request builder, event draft to API body, skip-reason text), then the components: timeline list + event sheet, Applications filter sheet and chips, select mode, update sheet, done bar with Undo, desktop table with side panel. Tabs become To prepare / Sent / Closed (R1, R8).
4. **Docs**: `docs/migration-checklist.md` entry for the columns and tables; `docs/prd-web-front.md` R2 part 2 note if it lists the scope.

## Test strategy (tests first; no network)

- **Events**: create/patch an interview with type and round (valid, invalid type, round 0, type on a non-interview = 422); `checked` records without a status change, needs a valid date, shows in `get_lifecycle_events`, ignored by `get_lifecycle_summary` stage and by `reconcile_lifecycle_status`; deleting the event that set the status recomputes it (FR-003); old rows read back with NULL type/round.
- **Tracking**: statuses default and filter, `applied_from/to` from the submitted event or the first `applied` history row, `last_news_before` including `checked`, `sort=last_news`, paging, 422 on a bad date, no change to `/v1/me/applications`.
- **Batch**: the six outcome mappings pinned; skip reasons (not allowed from status, future date, before application date, unknown job); missing/invalid default date or 0 or over 100 items = 422 with nothing written; per-row override; one job failing does not roll back another; response counts; scope `write:me`; another user's job skipped as not found; `no_reply` notes.
- **Undo**: a 20-job batch restores every job exactly (status, notes, changed_at, history, events), status-unchanged items (back-dated interview, checked) delete only their event, an item changed elsewhere is skipped and reported, only the newest non-undone batch, 409 after 60 minutes or twice, 404 foreign batch.
- **Migration/drift**: columns and tables added idempotently on an old DB; `schema_drift_audit` reports none; table-set assertions in `test_schema_drift.py` updated.
- **Web (vitest)**: filter model (presets, custom range, chips, count), query builder, batch request builder (required date, overrides), event draft (back-dated event keeps the current status), skip text, tab buckets; component tests for focus trap/Escape/selected-state-not-by-colour where the project already tests components.
- **OpenAPI snapshot** and generated web types regenerated in the same commit; `bash -n scripts/deploy.sh scripts/staging.sh`.

## Evals gate and release

The evals gate runs before `/speckit-implement` (schema, API, UI/`web/` spec) and again after implementation. Release (full process): branch, `ruff` + `pytest` + web checks green, CI green on both workflows for the exact SHA, staging on that exact SHA from the newest prod backup with LinkedIn off, the PO's check on staging (phone and desktop, synthetic data), ff-only merge, the PO pushes `main`, deploy only on the PO's explicit deploy go (merge approval is not the deploy go), then the SHA, `/api/health`, tailscale-serve checks and the drift audit. The two columns and two tables reach prod through `deploy.sh`'s storage init (additive); agents never write the live DB.

## Project Structure

```text
core/storage.py                         columns, tables, checked mark, tracking read, batch apply/undo
api/schemas.py, api/routers/me.py       additive fields, tracking, batch-status, batch undo
api/openapi.json, web/src/lib/api-types.d.ts   regenerated
web/src/features/applications/          page (tabs), filter sheet, chips, select mode, update sheet, done bar, desktop table, models + tests
web/src/features/job/                   timeline list, event sheet, models + tests
tests/                                  storage, API contract/auth/isolation, drift, openapi
docs/migration-checklist.md             spec 058 entry
```

## Risks and open points for the CTO

- **R-1 New tracking endpoint instead of extending `/v1/me/applications`** (research R1): deviates from FR-004's wording, keeps SC-004. Alternative: add the filters to `/v1/feed`; rejected (the feed is catalogue-shaped and has no lifecycle dates).
- **R-2 Batch bookkeeping: DECIDED, same transaction (CTO C2).** `record_lifecycle_event` and `record_checked_mark` take an optional `batch_id`; inside the job's own transaction, after the writes, the `status_batch_items` row (previous state, history id, interaction id) is inserted, so the change, the event and the undo record commit together or not at all.
- **R-3 Two new tables vs a `batch_id` column on `interactions`**: tables hold the previous state needed for an exact restore; a column alone cannot.
- **R-4 `checked` as an event type** touches readers of `interactions.type` (company/contact interaction lists, exports): audited by a test; Streamlit stays untouched.
- **R-5 Undo window 60 minutes, newest batch only: confirmed by the PO.**
- **R-6 `status_history` noise**: one history row per changed job, the same as the single path; unchanged-status items add none.
- **R-7 Tab model change** (In process merged into Sent) is visible to the PO: it is what the approved boards show.
- **R-8 Prod migration at deploy**: columns and tables are created by the storage init during the PO's deploy; the pre-deploy backup is the restore point.

## Complexity Tracking

No constitution violation. The one extra moving part is the batch bookkeeping pair of tables, justified by exact Undo (SC-002).

## Review conditions folded in (2026-12-20)

- **C1** the tracking endpoint is accepted (spec FR-004 aligned by the reviewer). **C2** batch bookkeeping in the same transaction as each job's change (`batch_id` kwarg through `record_lifecycle_event` / `record_checked_mark`); test: a failure injected after the event write leaves neither the change, the event nor the item. **C3** undo window 60 minutes, newest non-undone batch only, per-item conflict rule (a job changed after the batch is skipped and reported, never overwritten). **C4** `checked` stays invisible outside the application timeline and the tracking filter: the leak test covers every reader of `interactions` (company and contact interaction lists, company "last contact", dashboard and report counts, and the Streamlit views `company_detail.py`, `contact_detail.py`, `reports.py`). **C5** tabs To prepare / Sent / Closed accepted; the To prepare ordering (Needs you, Preparing, Ready) and its count are pinned by a test. **C6** columns and tables are declared in `core.storage.SCHEMA` and its migration so `core/schema_drift.py` sees them; staging from the newest prod backup is the migration rehearsal (storage init, drift audit PASS); rollback: the previous SHA ignores the new columns and tables.
- **E1** rehearse on a copy of real data: one batch of at least 10 jobs (No reply, two per-row dates), compare each job with its pre-batch state after Undo (status, notes, changed_at, events); ids and counts only. **E2** the PO times his month-end routine on staging, desktop (under 5 minutes for about 20 jobs) and phone; his merge go depends on it. **E3** the `checked` leak test runs against every reader above, Streamlit views included.
- Notes: skip reasons are plain words ("already rejected", "date before the application date"), never API codes; the UI text keeps the batch Undo distinct from the single-job undo (10 minutes).

## Implementation notes (T003–T015)

- Batch Undo is a dedicated per-job verified restore (`undo_status_batch`), not `undo_status_change`: the single-job rule "previous status equals the row before the history id or `new`" cannot hold for jobs whose tracking row was set without a history row (for example `ready`). Per job, one transaction: newest history row is the batch's, tracking status still equals the batch's, then restore exactly; otherwise skip as "changed since". The 60-minute window and newest-batch-only rules are enforced there.
- `status_batch_items.touched_tracking` (0 for `checked`) keeps Undo from rewriting `job_tracking` for status-unchanged items.
- `get_lifecycle_events(include_checked=False)` hides `checked` by default (Streamlit, summary, reconcile); only the API passes `True`. `record_lifecycle_event` never writes `checked`; `record_checked_mark` does.
- Company-level `interactions` readers in `core/storage.py` filter `type != 'checked'` (C4); the leak test is `tests/test_timeline_batch.py::test_checked_marks_do_not_leak_into_any_interactions_reader`.
- New tests live in `tests/test_timeline_batch.py` (storage and API in one file); guard/isolation lists updated.
- Web (T016–T023): pure models `trackingFilterModel`, `trackingRowModel`, `batchModel`, `eventDraftModel` (vitest, tests first); `SentTab` (filter, select, batch update, one Undo), `TrackingFilterSheet`, `UpdateForm`, `Timeline` + `EventSheet`; `useSheet` gives every new sheet a focus trap, Escape and focus return. The sheets use native radios/checkboxes/date inputs; selected state shows a tick as well as colour. At ≥1024 px, select mode becomes a split view: the list with per-row dates and the update form as a side panel. Tabs are To prepare / Sent / Closed; "In process" is folded into Sent.
- No DOM test environment exists in web/ (vitest runs in node), so the sheet accessibility checks (focus trap, Escape, 44 px targets, labels, reduced motion) are a manual checklist in `reviews/evals-final.md`.

## PO staging feedback (E2, 2026-12-21): Add past event

- A refused event (422) now returns the reason in plain words (`JobStorage.explain_lifecycle_error`); the sheet shows it as is, never a generic date message.
- For a job that is none/new/queued/ready, every event but Applied asks "When did you apply?" (required, on or before the event date). `POST /v1/me/jobs/{id}/events` takes an optional `applied_at`; storage records Applied then the event in one transaction (`record_lifecycle_event(applied_at=…)`), both or neither. Ignored when the job is already applied.
- Choices not reachable are disabled with the reason (archived/expired jobs); a closed (rejected/withdrawn) or offer application still takes back-dated events.
- `checked` needs an open application (applied, interviewing, offer).
- The sheet follows S058-Event-Sheet: bottom sheet with a grab handle and Close, chips (Applied, Interview invite, Interview, Offer, Rejected, No reply, Withdrawn), segmented interview type and round only for Interview, full-width 44 px Cancel/Add.
