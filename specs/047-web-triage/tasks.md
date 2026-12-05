# Tasks: Web triage (047)

**Input**: `specs/047-web-triage/` (spec, plan, research, data-model, contracts).

**Tests**: test-first (the blocking write path — B1 cv_agent, B3 undo — is proven by tests that fail before the code).

**Organization**: a single foundational phase (the `core/` + `api/` write/read path every story needs), then one phase per user story, then polish.

## Format: `[ID] [P?] [Story] Description`

---

## Phase 1: Foundational — transition graph + write path (blocking)

**Purpose**: the `core/` rules and `api/` endpoints every story depends on. No story UI work until this is green.

**⚠️ CRITICAL**: write the tests first and watch them FAIL, then implement.

### Tests (test-first — fail before the code)

- [ ] T001 [P] Write `tests/test_transitions.py` — the v2 graph: offered edges (`new`→queued/applied/archived; `queued`→applied/archived/new; `ready`→applied/archived/queued; `applied`/`interviewing`/`offer`/`rejected`/`withdrawn` lifecycle + archived; re-opens `rejected`/`withdrawn`/`expired`→new; `archived`→new; `offer`→archived) and **system** edges (`new`/`queued`/`ready`→`ready` and `→expired`); same-status is a no-op.
- [ ] T002 [P] Write `tests/test_undo.py` — archive→undo restores `status`/`notes` and leaves `status_history`, `interactions` and `job_tracking` **byte-identical** (row counts + values) (B3); a newer row or >10 min → `409` with nothing changed.
- [ ] T003 [P] Write `tests/test_cv_agent_status_path.py` — a cv_agent approve (`PUT /v1/me/jobs/{id}/status {"status":"ready"}`) and a skip (`{"status":"archived"}`) through the API both return `200` (B1 guard — the graph must not regress the agent).

### Implementation

- [ ] T004 [P] Implement `core/transitions.py` — `Transition`, the `TRANSITIONS` table (offered/system), `is_allowed(current, target)` (any edge) and `allowed_next_statuses(status)` (offered only).
- [ ] T005 [P] Implement `core/feed_filter.py` — `FeedFilter` + `apply(rows, filter)` + `facet_counts(rows, filter)`; parse `posted_date` defensively with `first_seen` fallback (S6); standard facet counts scoped to `status`/`min_score` (S2).
- [ ] T006 Implement `core/storage.py` — `set_note()`, `undo_status_change()` (one transaction: verify latest row + restore status/note/`changed_at` + delete the `status_history` and `interactions` rows), and the filtered feed query calling `feed_filter.apply` (S7 perf threshold). *Depends T004, T005.*
- [ ] T007 Implement `api/schemas.py` — `NextStatuses`, `NoteUpdate`, `UndoPayload`, facet param/response models (`extra="forbid"`).
- [ ] T008 Implement `api/routers/me.py` — `GET /v1/me/jobs/{id}/next-statuses`, `PUT /v1/me/jobs/{id}/status` (graph-enforced, **idempotent** same-status, additive `undo` field), `POST /v1/me/jobs/{id}/undo`, `PUT /v1/me/jobs/{id}/note`. *Depends T004, T006.*
- [ ] T009 Implement `api/routers/me.py` — extend `GET /v1/me/feed` (multi-`status`, facet params, `monitored_only`, `posted_within`) and add `GET /v1/me/feed/facets`. *Depends T005, T006.*

**Checkpoint**: `ruff` + `pytest` green; T001–T003 pass. Foundation ready.

---

## Phase 2: User Story 1 — Decide on a job from its page (P1) 🎯 MVP

**Goal**: archive (with a reason) or "To prepare" from the job page, with Undo and scroll restore.

**Independent Test**: open a `new` job → Archive with reason → `archived` (in Streamlit too) and gone from the Feed; open another → "To prepare" → `queued`; Undo restores it.

### Implementation

- [ ] T010 [US1] Regenerate the typed client (`npm run generate:api`) and add `nextStatuses`/`undo`/`note` calls in `web/src/lib/api.ts`.
- [ ] T011 [US1] Job action bar + archive-reason picker in `web/src/features/job/ActionBar.tsx` (renders `GET …/next-statuses` verbatim; Archive opens the reason list + optional text; "To prepare" = `queued`).
- [ ] T012 [US1] Undo toast (≥5 s) + Feed scroll restore in `web/src/components/UndoToast.tsx` and `web/src/features/feed/` (uses the `undo` payload).

**Checkpoint**: US1 works end-to-end; the job leaves the Feed and Undo brings it back.

---

## Phase 3: User Story 2 — Track an application (P1)

**Goal**: record `applied`/`interviewing`/`offer`/`rejected`/`withdrawn` with dates from the job page.

**Independent Test**: on a `queued` job mark applied with yesterday's date → `applied` + a dated lifecycle event in Streamlit.

### Implementation

- [ ] T013 [US2] Date sheet (default today, not in the future) + lifecycle actions in `web/src/features/job/` (driven by the `next-statuses` `requires_date` flag; rejected/withdrawn accept an optional note).

**Checkpoint**: US2 works; the date-confirmed lifecycle write shows in Streamlit's timeline.

---

## Phase 4: User Story 3 — Applications tab (P1)

**Goal**: four stage buckets with counts, most-recent-first.

**Independent Test**: queue a job → it's under To prepare; mark applied → it moves to Sent.

### Implementation

- [ ] T014 [US3] Applications tab — four buckets (To prepare `queued`/`ready` · Sent `applied` · In process `interviewing`/`offer` · Closed `rejected`/`withdrawn`/`archived`/`expired`) with counts + paging in `web/src/features/applications/` (uses multi-status `GET /feed`).

**Checkpoint**: US3 lists the acted-on jobs; a Streamlit change reflects on return.

---

## Phase 5: User Story 6 — Filter the Feed (P1)

**Goal**: server-side filter sheet with exact counts and URL-persisted state.

**Independent Test**: work mode Remote + posted ≤14d → every listed job matches, count exact, filters survive open/close/reload/share.

### Implementation

- [ ] T015 [US6] Filter sheet + facet controls in `web/src/features/feed/FilterSheet.tsx` (values from `GET …/feed/facets`, including "Unknown"; OR-within/AND-across).
- [ ] T016 [US6] Filter URL codec (read on mount, replace on change) + active-filter count + clear-all + empty state in `web/src/features/feed/` (FR-021/FR-022).

**Checkpoint**: US6 filters the whole Feed server-side with an exact count.

---

## Phase 6: User Story 4 — Note (P2)

**Goal**: save a note without changing status or history.

**Independent Test**: edit a `queued` job's note → saved, status + history unchanged, visible in Streamlit.

### Implementation

- [ ] T017 [US4] Note editor + leave-warning in `web/src/features/job/` (uses `PUT …/note`).

---

## Phase 7: User Story 5 — Swipe triage (P2)

**Goal**: swipe left (archive) / right (queue) from the Feed, with a keyboard/row-menu fallback.

**Independent Test**: swipe a row → same result as US1, with Undo.

### Implementation

- [ ] T018 [US5] Swipe gestures + desktop keyboard/row-menu fallback in `web/src/features/feed/`.

---

## Phase 8: Polish & cross-cutting

- [ ] T019 [P] Accessibility pass on the new screens (zero failing audits, 44 px targets) — `web/src/` (SC-005).
- [ ] T020 [P] Guard test: `web/` holds no transition/filter business rule duplicated from `core/` (Principle IV) — `tests/` or a `web/` test.
- [ ] T021 Run `quickstart.md` + DoD (parity fingerprint, FELFEL/Lausanne) + SC-007 first-page perf check (push the filter into SQL if > ~300 ms).

---

## Dependencies & Execution Order

- **Foundational (Phase 1)** blocks everything. Tests T001–T003 first (fail), then T004–T009.
- **US1 (Phase 2)** is the MVP; it needs only Phase 1.
- **US2, US3, US6** (P1) follow; **US4, US5** (P2) last. Each story is independently testable once Phase 1 is done.

## Parallel Opportunities

- Phase 1 tests T001–T003 in parallel; T004/T005 (different new `core/` modules) in parallel.
- After Phase 1: US1 and US6 touch different `web/` trees and can proceed in parallel; US4/US5 are independent of each other.

## MVP Scope

Phase 1 + US1 (archive / queue / undo) — the "act on a job" core the PO called out. Filters (US6) ship next.

## Notes

- `core/storage.py` is touched only for `set_note`, the undo transaction and the filtered query (minimal frozen-file diff — plan Complexity Tracking).
- The API `PUT /status` response stays `JobPrepare` + optional `undo` (B2, non-breaking for the cv_agent and generated types).
- Verify T001–T003 fail before implementing; commit per task group; stop at checkpoints.
