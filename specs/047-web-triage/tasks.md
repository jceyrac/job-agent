# Tasks: Web triage (047)

**Input**: `specs/047-web-triage/` (spec, plan, research, data-model, contracts).

**Tests**: test-first. Every foundational piece gets a failing test before its implementation (cto B1/B3, evals E2).

**Gates**: Phase 1 (backend) starts once E1–E4 are fixed. **Phase 2+ (UI) starts only after the PO approves the new mockups** — filter sheet, archive-reason picker, date sheet, Undo bar (F5).

## Format: `[ID] [P?] [Story] Description`

---

## Phase 1: Foundational — transition graph + write path (blocking)

**Purpose**: the `core/` rules and `api/` endpoints every story depends on. No story UI until this is green.

**⚠️ Write the tests first and watch them FAIL, then implement.**

### Tests (test-first)

- [X] T001 [P] Write `tests/test_transitions.py` — the v2 graph: offered edges (incl. `queued`→new, `ready`→queued, re-opens, `offer`→archived) and **system** edges (`new`/`queued`/`ready`→`ready`, `→expired`); same-status is a no-op.
- [X] T002 [P] Write `tests/test_undo.py` — archive→undo restores `status`/`notes` and leaves `status_history`, `interactions` and `job_tracking` **byte-identical**, covering three cases: (1) job had a prior row with a note, (2) job had **no** `job_tracking` row before (`had_row=false` → Undo deletes the created row), (3) note saved on a `new` job → archive → undo **keeps the row and the note** (`had_row=true`); a newer row or >10 min → `409` with nothing changed (B3/E3/loop-2).
- [X] T003 [P] Write `tests/test_cv_agent_status_path.py` — a cv_agent approve (`PUT …/status {"status":"ready"}`) and a skip (`{"status":"archived"}`) through the API both return `200` (B1 guard).
- [X] T004 [P] Write `tests/test_feed_filter.py` — `FeedFilter`: OR within a facet, AND across; `unknown` selects null/empty/`"unknown"`; an unset facet keeps unknowns (Principle IX); `posted_within` over real `posted_date` formats with the `first_seen` fallback (E2/S6).
- [X] T005 [P] Write `tests/test_me_writes.py` — `GET /next-statuses` returns offered edges only (system hidden) and 404 on an unknown job (FR-005); `PUT /status` same-status is a 200 no-op with no history row (S1) and a disallowed edge is refused with nothing written (FR-007); `PUT /note` changes the note, leaves status unchanged, and writes **no** `status_history` and **no** `interactions` row (FR-009) (E2).
- [X] T006 [P] Write `tests/test_feed_api.py` — `/feed` multi-`status` and exact `total` under filters (FR-020); `/feed/facets` scoped to `status`/`min_score`, standard counts, `unknown` present (E2/S2).

### Implementation

- [X] T007 [P] Implement `core/transitions.py` — `Transition`, the `TRANSITIONS` table (offered/system), `is_allowed(current, target)`, `allowed_next_statuses(status)`.
- [X] T008 [P] Implement `core/feed_filter.py` — `FeedFilter`, `apply(rows, filter)`, `facet_counts(rows, filter)` (defensive `posted_date` parse, standard counts).
- [X] T009 Implement `core/storage.py` — `set_note()`, `undo_status_change()` (one transaction: verify latest row + `previous` + restore, delete the `status_history` and `interactions` rows, and **delete the `job_tracking` row when none existed before**), and the filtered feed query. *Depends T007, T008.*
- [X] T010 Implement `api/schemas.py` — `NextStatuses`, `NoteUpdate`, `UndoPayload` (with `previous`), facet param/response models.
- [X] T011 Implement `api/routers/me.py` — `GET /jobs/{id}/next-statuses`, `PUT /jobs/{id}/status` (graph-enforced, idempotent, additive `undo`), `POST /jobs/{id}/undo`, `PUT /jobs/{id}/note`; **call `log_write` on `/undo` and `/note`** (F1/FR-013). *Depends T007, T009.*
- [X] T012 Implement `api/routers/me.py` — extend `GET /feed` (multi-`status`, facets, `monitored_only`, `posted_within`) and add `GET /feed/facets`. *Depends T008, T009.*
- [X] T013 Implement the `web_actions_enabled` config key (default `off`) + read + exposure to the front (e.g. a field on `GET /v1/me` or a config read) (E1/FR-016).

**Checkpoint**: `ruff` + `pytest` green; T001–T006 pass; the flag key reads back. Foundation ready.

---

## Phase 2: User Story 1 — Decide on a job from its page (P1) 🎯 MVP

**Goal**: archive (with a reason) or "To prepare" from the job page, with Undo and scroll restore.

**Independent Test**: open a `new` job → Archive with reason → `archived` (in Streamlit too) and gone from the Feed; open another → "To prepare" → `queued`; Undo restores it.

> **Gate**: this phase starts after the PO approves the archive-reason picker + Undo bar mockups (F5).

### Tests

- [X] T014 [P] [US1] Vitest for the Undo flow — the `undo` payload (with `previous`) is echoed to the API, and a `409` shows the "job changed elsewhere" message (F3).

### Implementation

- [X] T015 [US1] Regenerate the typed client (`npm run generate:api`) and add `nextStatuses`/`undo`/`note` calls in `web/src/lib/api.ts`.
- [X] T016 [US1] Job action bar + archive-reason picker in `web/src/features/job/ActionBar.tsx` (renders `GET …/next-statuses` verbatim; Archive opens the reason list + optional text; "To prepare" = `queued`; **disable the action while its request is pending** — F2).
- [X] T017 [US1] Undo toast (≥5 s) + Feed scroll restore in `web/src/components/UndoToast.tsx` and `web/src/features/feed/`.

**Checkpoint**: US1 works end-to-end; the job leaves the Feed and Undo brings it back.

---

## Phase 3: User Story 2 — Track an application (P1)

**Goal**: record `applied`/`interviewing`/`offer`/`rejected`/`withdrawn` with dates, and show the job's status, note and lifecycle events read-only.

**Independent Test**: on a `queued` job mark applied with yesterday's date → `applied` + a dated lifecycle event in Streamlit.

### Implementation

- [X] T018 [US2] Job page shows the current status, the note and the lifecycle events with dates (read-only) in `web/src/features/job/` — uses the existing `GET /jobs/{id}` which already returns `events` (E4/FR-008).
- [X] T019 [US2] Date sheet (default today, not in the future) + lifecycle actions in `web/src/features/job/` (driven by the `requires_date` flag; rejected/withdrawn accept an optional note).

**Checkpoint**: US2 works; the date-confirmed lifecycle write shows in Streamlit's timeline.

---

## Phase 4: User Story 3 — Applications tab (P1)

**Goal**: four stage buckets with counts, most-recent-first.

**Independent Test**: queue a job → it's under To prepare; mark applied → it moves to Sent.

### Implementation

- [X] T020 [US3] Applications tab — four buckets (To prepare `queued`/`ready` · Sent `applied` · In process `interviewing`/`offer` · Closed `rejected`/`withdrawn`/`archived`/`expired`) with counts + paging in `web/src/features/applications/`.

**Checkpoint**: US3 lists the acted-on jobs; a Streamlit change reflects on return.

---

## Phase 5: User Story 6 — Filter the Feed (P1)

**Goal**: server-side filter sheet with exact counts and URL-persisted state.

**Independent Test**: work mode Remote + posted ≤14d → every listed job matches, count exact, filters survive open/close/reload/share.

### Tests

- [X] T021 [P] [US6] Vitest for the filter URL codec — round-trip, `unknown` values, clear-all (F3).

### Implementation

- [X] T022 [US6] Filter sheet + facet controls in `web/src/features/feed/FilterSheet.tsx` (values from `GET …/feed/facets` incl. "Unknown"; OR-within/AND-across).
- [X] T023 [US6] Filter URL codec (read on mount, replace on change) + active-filter count + clear-all + empty state in `web/src/features/feed/` (FR-021/FR-022).

**Checkpoint**: US6 filters the whole Feed server-side with an exact count.

---

## Phase 6: User Story 4 — Note (P2)

**Goal**: save a note without changing status or history.

**Independent Test**: edit a `queued` job's note → saved, status + history unchanged, visible in Streamlit.

### Implementation

- [X] T024 [US4] Note editor + leave-warning in `web/src/features/job/` (uses `PUT …/note`).

---

## Phase 7: User Story 5 — Swipe triage (P2)

**Goal**: swipe left (archive) / right (queue) from the Feed, with a keyboard/row-menu fallback.

**Independent Test**: swipe a row → same result as US1, with Undo.

### Implementation

- [X] T025 [US5] Swipe gestures + desktop keyboard/row-menu fallback in `web/src/features/feed/` (**disable while a request is pending** — F2).

---

## Phase 8: Polish, release & validation

- [X] T026 [P] Accessibility pass on the new screens (zero failing audits, 44 px targets) (SC-005).
- [X] T027 [P] Guard test: `web/` holds no transition/filter business rule duplicated from `core/` (Principle IV).
- [ ] T028 Create + get PO approval for the new mockups (filter sheet, archive-reason picker, date sheet, Undo bar) — unblocks Phase 2+ (F5).
- [ ] T029 Release (F4): staging run with `web_actions_enabled=on` (quickstart + Lighthouse on the new screens) → prod deploy with the flag **off** → DoD (nightly cron after the release-B check is green, tracker smoke, parity, FELFEL/Lausanne) → flip the flag **on**, and confirm **off → read-only app / on → actions in < 1 min with no redeploy** (E1/FR-016, SC-003/SC-006).

---

## Dependencies & Execution Order

- **Foundational (Phase 1)** blocks everything. Tests T001–T006 first (fail), then T007–T013.
- **US1 (Phase 2)** is the MVP; needs Phase 1 + approved mockups (T028).
- **US2, US3, US6** (P1) follow; **US4, US5** (P2) last. Each story is independently testable once Phase 1 is done.

## Parallel Opportunities

- Phase 1 tests T001–T006 in parallel; T007/T008 (different new `core/` modules) in parallel.
- After Phase 1: US1 and US6 touch different `web/` trees and can proceed in parallel; US4/US5 are independent.

## MVP Scope

Phase 1 + US1 (archive / queue / undo) — the "act on a job" core. Filters (US6) ship next.

## Notes

- `core/storage.py` is touched only for `set_note`, the undo transaction (incl. deleting the `job_tracking` row when none existed) and the filtered query.
- The API `PUT /status` response stays `JobPrepare` + optional `undo` (B2, non-breaking).
- `interaction_id` in the undo payload is `null` for undoable moves today; T002 asserts no interaction row is created.
- Verify T001–T006 fail before implementing; commit per task group; stop at checkpoints.
