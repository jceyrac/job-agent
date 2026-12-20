# Tasks: Applications part 2, editable timeline and batch update (spec 058)

**Input**: `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/api.md`, `quickstart.md`, `mockups/`.
**Rules**: tests first. A task that is red by design is ticked but committed together with the task that makes it green. Commit at every green point (`ruff check .` and `python -m pytest tests/`; web changes also lint, typecheck, vitest, build); run `git branch --show-current` before each commit; explicit paths; trailer `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Worktree `/Users/jeanclaudevd/AI-Suite/job_agent-058`; never touch the 048 checkout. **No prod writes by agents** (the columns and tables reach prod through `deploy.sh`'s storage init on the PO's deploy go). API changes additive only. The mockups are approved: implement them, add nothing. Synthetic data only in tests and staging checks.

Format: `- [ ] Txxx [P?] [US?] description with file path`. Stories: US1 timeline editing (P1), US2 filters (P1), US3 batch update and Undo (P1), US4 desktop (P2).

## Phase 1: Gate before code

- [ ] T001 **STOP: CTO review** of `plan.md` (new tracking endpoint vs FR-004 wording R-1, batch bookkeeping transaction R-2, tables R-3, `checked` readers R-4, undo window R-5, tab change R-7); record in `specs/058-applications-timeline-batch/reviews/cto.md`.
- [ ] T002 **STOP: evals gate** (schema, API, UI/`web/`): `reviews/evals.md`; fold conditions into `plan.md` and these tasks. The PO confirms the assumed defaults (research R9: 60-minute undo window, 100-job limit, the tracking endpoint, "checked" resets the no-news clock).

## Phase 2: Foundation (storage, no API yet)

- [ ] T003 [P] Tests first in `tests/test_storage.py` (RED): the two columns exist after init and a second init changes nothing; an old DB without them gets them (idempotent migration); existing events read back with NULL type/round; `record_checked_mark` writes one `checked` interaction with no status change, refuses a future date and a date before the application date; `get_lifecycle_events` returns `checked` and the new fields; `get_lifecycle_summary` stage and `reconcile_lifecycle_status` ignore `checked`; `update_lifecycle_event` changes type/round of an interview and refuses them on other events; `undo_status_change` default age limit unchanged (600 s) and `max_age_seconds` honoured.
- [ ] T004 Implement in `core/storage.py`: `interview_type`/`interview_round` in the `interactions` `CREATE TABLE` and in `_migrate_application_lifecycle` Part A; `checked` in `_LIFECYCLE_EVENT_TYPES`/`_LIFECYCLE_DIRECTION` and the `get_lifecycle_events` whitelist; `record_checked_mark`; type/round on `record_lifecycle_event` and `update_lifecycle_event`; `undo_status_change(max_age_seconds=600)`. Makes T003 green.
- [ ] T005 [P] Tests first in `tests/test_storage.py` and `tests/test_schema_drift.py` (RED): `status_batches` and `status_batch_items` created idempotently with `user_id`; the table-set assertions at `tests/test_schema_drift.py:74,369` updated; drift audit clean on a migrated old DB.
- [ ] T006 Implement the two tables in `core/storage.py` (`CREATE TABLE IF NOT EXISTS`, index on `(user_id, created_at DESC)`). Makes T005 green.

## Phase 3: US1 - Fix and complete one application's timeline (P1)

- [ ] T007 [US1] Tests first in `tests/test_api_contract.py` (RED): `POST /v1/me/jobs/{id}/events` with an interview + `interview_type` + `interview_round` (200, fields echoed on `LifecycleEvent`); invalid type, round 0, type on a non-interview = 422; `event: checked` with `new_status` equal to the current status records it, a different `new_status` = 422; `PATCH` accepts type/round (alone counts as a field); deleting the event that set the status recomputes the status from the remaining events (FR-003, status_history row added) and deleting the only interview returns `interviewing` to `applied`; a back-dated event (date before the latest) keeps the current status; `GET /v1/me/jobs/{id}` returns the new fields; scopes `write:me`; another user's event id = 404.
- [ ] T008 [US1] Implement in `api/schemas.py` (`LifecycleEventType.checked`, `InteractionType.checked`, optional fields on `LifecycleEventCreate`/`LifecycleEventUpdate`/`LifecycleEvent`, validators) and `api/routers/me.py` (events create/patch pass type/round; `checked` branch). Makes T007 green.

## Phase 4: US2 - Find the applications to update (P1)

- [ ] T009 [US2] Tests first in `tests/test_storage.py` and `tests/test_api_contract.py` (RED): `get_tracked_applications` and `GET /v1/me/applications/tracking`: default statuses applied/interviewing/offer; `status` filter incl. closed ones; `applied_at` from the submitted event, else the first `applied` history row, else NULL; `applied_from/applied_to` inclusive; `last_news_before` exclusive, counts `checked`, falls back to `applied_at`; `sort=last_news` oldest first, NULLs first; paging and `total`; 422 on a bad date; a job applied without any CV row is listed; `GET /v1/me/applications` output unchanged; read scope; user isolation.
- [ ] T010 [US2] Implement `JobStorage.get_tracked_applications` in `core/storage.py`, schemas `TrackedApplication`/`TrackedApplicationEnvelope` in `api/schemas.py`, and the route in `api/routers/me.py` (declared before any `/applications/{...}` path). Makes T009 green.

## Phase 5: US3 - Update several at once, with one Undo (P1)

- [ ] T011 [US3] Tests first in `tests/test_storage.py` (RED) for `apply_status_batch` / `undo_status_batch`: the six outcome mappings pinned (status, event type, outcome, notes incl. "No reply" plus given notes); per-row date override; skip reasons (not allowed from its status, future date, before application date, unknown job id); one skipped job never blocks or rolls back another; a bookkeeping row per updated job; back-dated interview on an already interviewing job and `no_change` create no status_history row; Undo of a 20-job mixed batch restores every job exactly (status, notes, changed_at, status_history, events) (SC-002); an item changed elsewhere is skipped and reported, the rest restored; only the newest non-undone batch; second undo and after 60 minutes refused; a job of another user is skipped as not found.
- [ ] T012 [US3] Implement `apply_status_batch` and `undo_status_batch` in `core/storage.py` (per job: `get_undo_context`, then `record_lifecycle_event` or `record_checked_mark`, then the item row; undo through `undo_status_change(max_age_seconds=3600)` or an event delete for status-unchanged items). Makes T011 green.
- [ ] T013 [US3] Tests first in `tests/test_api_contract.py`, `tests/test_api_auth.py`, `tests/test_isolation.py` (RED): `POST /v1/me/applications/batch-status` contract (response shape, counts, `undo_until`); 422 for a missing/invalid date, empty list, over 100 items, unknown outcome (nothing written); 403 without `write:me`; `POST /v1/me/applications/batches/{id}/undo` 200/404/409; `log_write` called; `tests/test_api_guard.py` still passes (no SQL in `api/`).
- [ ] T014 [US3] Implement schemas (`BatchStatusRequest/Item/Result/Response`, `BatchUndoResponse`) and the two routes in `api/routers/me.py`. Makes T013 green.
- [ ] T015 Regenerate `api/openapi.json` and web types in the same commit (`cd web && npm run generate:api && npm run check:api`); OpenAPI snapshot test green.

## Phase 6: Web (US1-US4), models first

- [ ] T016 [P] Tests first (vitest, RED) for the pure models in `web/src/features/applications/` and `web/src/features/job/`: `trackingFilterModel` (presets this month / last month / last 3 months / custom range, last news 14/30/60 d to a date, query string, chips, active count, clear); `batchModel` (request body from selection + outcome + required default date + overrides, refuses a missing date, outcome labels, skip-reason text, result summary "3 updated"); `eventDraftModel` (what-happened choice to event + `new_status`, a back-dated event keeps the current status, interview needs type and round, date required and never prefilled, future date refused client-side); tab buckets (To prepare, Sent = applied+interviewing+offer, Closed) in `applicationsOrder`.
- [ ] T017 Implement the models (T016 green) and the typed client calls in `web/src/lib/api.ts` (`trackedApplications`, `batchStatus`, `undoBatch`, event create/patch with type/round).
- [ ] T018 [US1] Timeline UI in `web/src/features/job/` (list newest first, each event opens the event sheet; "Add past event"; bottom bar Change status / Log interview; delete with confirmation; the 054 "CV approved/Applied" read-only lines kept as shown on `S058-Timeline`), wired into `JobPage.tsx`; sheet traps focus, closes on Escape, 44 px targets.
- [ ] T019 [US1] Event sheet (`S058-Event-Sheet`): what happened, interview type (phone/video/on-site) and round, required date, notes; edit mode adds Delete.
- [ ] T020 [US2] Applications filter sheet, chips and Filter button with the count (`S058-Filters`, `S058-Applications`), "Show N" from the tracking `total`; tabs become To prepare / Sent / Closed; the Sent tab reads the tracking endpoint ordered oldest news first; other tabs unchanged (SC-004).
- [ ] T021 [US3] Select mode, "Select all N", bottom bar "N selected · Update…", the update sheet with outcome choice, required "Date for all" and per-row date overrides, notes (`S058-Update`, `S058-Update-Sheet`); after the update the rows stay with a check, skipped rows show their reason, one Undo (`S058-Update-Done`); native tick boxes and radios, selected state not by colour alone.
- [ ] T022 [US4] Desktop layout (`S058-Desktop-Update`): table with tick boxes and a per-row date column, outcome panel on the right at wide widths; same models and requests.
- [ ] T023 [P] Accessibility and states checks (vitest where components are tested, otherwise a short manual checklist in the evals-final report): focus trap and Escape on all sheets, visible focus, 44 px targets, labels on inputs, loading/empty/error states for the list and the sheets, reduced-motion respected.

## Phase 7: Cross-cutting

- [ ] T024 [P] Reader audit test in `tests/test_storage.py` (RED then green): company and contact interaction reads and the Streamlit-facing helpers tolerate `checked` and NULL type/round (no exception, rendered as a plain note); fix only if the test shows a break.
- [ ] T025 [P] Docs: `docs/migration-checklist.md` entry "Spec 058 — timeline and batch" (the two columns and two tables created by storage init at deploy, drift audit, pre-deploy backup as restore point, no agent prod write, first month-end check), PRD note if the scope list needs it.
- [ ] T026 Full local run: `ruff check .`, `python -m pytest tests/`, web `npm run generate:api && npm run typecheck && npm run lint && npx vitest run && npm run build`, `npm run check:api`, `bash -n scripts/deploy.sh scripts/staging.sh`; `tracker_views/`, `lint.py`, `graph.py`, `select.py` untouched.

## Phase 8: Release

- [ ] T027 **STOP: post-implementation evals gate** (agent `evals`): acceptance criteria, SC-001..SC-004, the boards vs the build; record in `reviews/evals-final.md`; fix findings.
- [ ] T028 Release candidate: commit, push the branch, CI green on **both workflows for the exact SHA** (`gh run view`, not `gh run watch`).
- [ ] T029 Staging on that exact SHA from the newest prod backup, LinkedIn off; run quickstart steps 1 to 7 with synthetic jobs; counts and PASS/FAIL only.
- [ ] T030 **STOP: the PO's check on staging** (phone and desktop: timeline edit, filters, a batch of 3 and Undo).
- [ ] T031 **STOP for the PO's merge approval.** Then tear staging down (I started it), `git merge --ff-only <full-sha>` onto `main` in `/Users/jeanclaudevd/AI-Suite/job_agent-main` (refuse non-ff; merge `main` into the branch first and re-run CI if `main` moved), tell the PO to push `main` himself. **Do not deploy.**
- [ ] T032 **STOP for the PO's explicit deploy go** (merge approval is not the deploy go). On the go: `./scripts/deploy.sh` on verva; verify `git -C /opt/job-agent rev-parse HEAD` equals the merged SHA, `/api/health` shows it, the drift audit is clean and the two columns and tables exist (read-only check), `tailscale serve status` lists `tcp 8501` and `/` and `/api` on 8443, containers up with no tracebacks. If any step needs a prod data or schema write beyond the storage init: stop and ask.
- [ ] T033 After the first month-end (PO): report whether he still needed Streamlit for status updates (SC-003) and how long the routine took (SC-001). Read-only.

## Dependencies and order

- T001 and T002 block everything. Phase 2 (T003-T006) blocks the API phases. US1 (T007-T008), US2 (T009-T010) and US3 (T011-T014) are independent after Phase 2 but all edit `core/storage.py` and `api/routers/me.py`: run them in order US1, US2, US3. T015 after T014. Web (T016-T023) after T015; T018-T019 (US1) can start once T008 and T015 are done. T024-T025 are parallel with the web. T026 before T027; T027 before T028.
- STOPs: T001 (CTO), T002 (evals and the defaults), T027 (evals-final), T030 (PO staging check), T031 (merge approval), T032 (deploy go).
- Parallel: T003 with T005 tests, T016, T023, T024, T025.

## Implementation strategy

MVP is US1 + US3 (timeline editing and the batch update), because the month-end routine needs both; US2 (filters) is what makes the batch usable and ships in the same release; US4 (desktop table) is the last UI task. One release; no partial deploy.
