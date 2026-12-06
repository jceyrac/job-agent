# Tasks: Schema drift fix — Undo blocked on prod

**Input**: Design documents from `/specs/049-schema-drift-fix/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, quickstart.md

**Tests**: test-first (TDD) — the four named test areas below (collapse rule, row counts + checksum verification, idempotence, deploy-time drift check) are written to **FAIL** before their implementation.

**Organization**: grouped by user story; each story independently testable.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: parallel (different files, no dependency on incomplete tasks)
- **[Story]**: maps to a spec user story (US1–US5)
- Exact file paths in every description.

## Path Conventions

- `core/schema_drift.py` — declared schema + diff + collapse + rebuild (new)
- `scripts/schema_drift_audit.py` — read-only drift audit CLI (new)
- `scripts/migrate_schema_drift.py` — one-shot rebuild migration CLI (new)
- `core/storage.py` — `_init_db` gains the warn-and-serve guard call
- `scripts/deploy.sh` — gains the blocking pre-deploy drift check
- `tests/test_schema_drift.py` — the test-first suite (new)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: The single source of truth that every other task reads.

- [ ] T001 Create `core/schema_drift.py` with the declared-schema map `SCHEMA` — one entry per table (column name → `type`/`notnull`/`pk`/`default`, plus the index list), mirroring `_init_db`'s `SCHEMA` exactly, and an `ALLOWLIST` holding the three legacy `jobs` columns (`company_country`, `company_size`, `industry_sector`) so a strict diff doesn't flag them (cto C3).

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The live-vs-declared diff, shared by the audit (US2), the guard (US2) and the migration's "what to rebuild" decision (US1).

**⚠️ CRITICAL**: no user-story work starts before the diff is correct.

- [ ] T002 Implement `diff_live_schema(conn)` in `core/schema_drift.py` — compare the live `sqlite_master` + `PRAGMA table_info` against `SCHEMA` and return a list of drift dicts (column `type`/`notnull`/`pk` mismatches, missing/extra columns, missing indexes); `ALLOWLIST`ed columns are never flagged.

**Checkpoint**: `diff_live_schema` reports `status_history.id` (`INT` vs `INTEGER PRIMARY KEY`), the five `user_id notnull` gaps, and does **not** report the three `jobs` columns.

---

## Phase 3: User Story 1 — Undo works on prod after the migration (Priority: P1) 🎯 MVP

**Goal**: the one-shot rebuild migration (rebuild drifted tables, collapse `status_history`, verify counts + checksum, idempotent) so a write→Undo round-trip on a migrated DB is byte-identical.

**Independent Test**: on a drifted snapshot copy, run the migration; every drifted table matches `SCHEMA`, `status_history` ids are `1..N` in `rowid` order and collapsed to `4,675` rows; a queue→Undo round-trip leaves `status_history`/`interactions`/`job_tracking` byte-identical.

### Tests for User Story 1 (write FIRST, must FAIL) ⚠️

- [ ] T003 [P] [US1] `test_collapse_keeps_first_of_each_run` in `tests/test_schema_drift.py` — feed `collapse_same_status` rows with consecutive same-status repeats (`archived,archived,archived`) and real alternations (`new,archived,new`); assert only the first of each same-status run survives and the alternations are all kept. FAILS: `collapse_same_status` doesn't exist yet.
- [ ] T004 [P] [US1] `test_migration_verifies_counts_and_checksum` in `tests/test_schema_drift.py` — build a drifted fixture, run the rebuild, assert per-table row counts and a non-`id` checksum (ordered by `rowid`/new `id`) match before/after, and `status_history` collapses `504,845 → 4,675` (the dry-run figure). FAILS: `rebuild_drifted_tables` doesn't exist yet.
- [ ] T005 [P] [US1] `test_migration_idempotent` in `tests/test_schema_drift.py` — run the rebuild twice; the second run is a no-op (byte-identical, `migrations` records the migration exactly once). FAILS: migration doesn't exist yet.

### Implementation for User Story 1

- [ ] T006 [US1] Implement `collapse_same_status(rows)` in `core/schema_drift.py` — per job, order by `rowid`, keep the first row of each same-status run (real `new↔archived` alternations preserved).
- [ ] T007 [US1] Implement `rebuild_drifted_tables(conn, *, collapse=True)` in `core/schema_drift.py` — one transaction: for each drifted table, recreate it with the `SCHEMA` (ids in `rowid` order), collapse `status_history` same-status runs, backfill `user_id` = default user (cto C4), verify row counts + non-`id` checksum before/after (cto C6); a NULL census (C4) is printed for the PO, never silently dropped.
- [ ] T008 [US1] Implement `scripts/migrate_schema_drift.py` CLI (`--db`, `--backup-dir`, `--dry-run`) — take a backup first, run `rebuild_drifted_tables`, print before/after counts, record `schema_drift_rebuild_20261206` in `migrations`; idempotent (a re-run is a no-op).

**Checkpoint**: US1 works independently — migration collapses to `4,675`, ids real, round-trip byte-identical.

---

## Phase 4: User Story 2 — Drift is detected loudly, never silently (Priority: P1)

**Goal**: the read-only audit CLI + the runtime warn-and-serve guard + the blocking deploy gate.

**Independent Test**: the audit exits non-zero on a drifted DB and zero on a fresh/migrated one; opening a drifted DB through `JobStorage` logs + records a drift flag without crashing; `scripts/deploy.sh` aborts before switching containers on drift.

### Tests for User Story 2 (write FIRST, must FAIL) ⚠️

- [ ] T009 [P] [US2] `test_audit_exits_nonzero_on_drift` in `tests/test_schema_drift.py` — run `scripts/schema_drift_audit.py --db <drifted>` and assert a non-zero exit + the `status_history.id` diff on stdout; a fresh DB exits zero. FAILS: audit script doesn't exist yet.
- [ ] T010 [P] [US2] `test_guard_warns_does_not_raise` in `tests/test_schema_drift.py` — `JobStorage(<drifted>)` succeeds (no raise) and records a `config` drift flag (e.g. `schema_drift`); `JobStorage(<fresh>)` records no flag. FAILS: `_init_db` doesn't call the guard yet.

### Implementation for User Story 2

- [ ] T011 [US2] Implement `scripts/schema_drift_audit.py` CLI (`--db`) — print the `diff_live_schema` result, exit non-zero on any drift (read-only, stdlib only).
- [ ] T012 [US2] Wire the guard into `core/storage.py::_init_db` — after migrations, call `diff_live_schema`; on drift log an error and `set_config` a drift flag (surfaced in `/v1/health`), **keep serving** (cto C3).
- [ ] T013 [US2] Add the deploy gate to `scripts/deploy.sh` — run `scripts/schema_drift_audit.py` against the live DB **before** switching containers and abort the deploy on a non-zero exit.

**Checkpoint**: US2 works independently — drift is loud (audit/deploy) but never fatal at runtime.

---

## Phase 5: User Story 3 — Staging is a byte copy of the live DB (Priority: P1)

**Goal**: staging reproduces prod schema (so a green staging Undo proves a green prod Undo), with a non-null `history_id` assertion.

**Independent Test**: the staging DB's `status_history.id` is `INT` before the migration and `INTEGER PRIMARY KEY` after; a staging write→Undo returns a non-null `history_id`.

- [ ] T014 [US3] Verify `scripts/staging.sh` step 4 already copies the latest backup byte-for-byte (no dump/rebuild); add the **staging Undo smoke** to the release DoD — a scripted write→Undo through the staging API that **asserts a non-null `history_id`** (cto C2), so a lenient build can't hide the drift again.

**Checkpoint**: US3 works independently — staging schema equals prod schema, and the smoke asserts non-null ids.

---

## Phase 6: User Story 4 — Remove the 4 test-artefact rows (Priority: P2)

**Goal**: delete the smoke rows precisely once ids are real.

**Independent Test**: the 4 rows are gone and no other row is touched.

- [ ] T015 [US4] Operational step — after the migration gives real ids, locate the 4 rows by `job_id` + `changed_at` (2 from the 2026-12-04 release-A smoke, 2 from the 2026-12-06 R1 smoke), show them to the PO, delete by id. **Staging first; prod only after the evals gate + PO sign-off.**

---

## Phase 7: User Story 5 — Re-run the R1 DoD and switch the flag on (Priority: P2)

**Goal**: close the loop on R1.

**Independent Test**: the write→Undo round-trip passes on prod through the API; the PO flips `web_actions_enabled`.

- [ ] T016 [US5] Operational step — re-run the R1 DoD write test (queue → Undo byte-identical) on prod through the API; then the **PO** switches `web_actions_enabled` on. **Do not run in this session; prod is not changed until the PO acts.**

---

## Phase 8: Polish & Cross-Cutting Concerns

- [ ] T017 [P] Run `specs/049-schema-drift-fix/quickstart.md` end-to-end on a byte copy (audit reproduces drift → migration idempotent → counts/checksum unchanged → Undo byte-identical → guard warns-and-serves, audit non-zero).
- [ ] T018 [P] Record the release note (migration `schema_drift_rebuild_20261206` + guard + deploy gate) in `docs/` per the repo's release process.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependencies.
- **Foundational (Phase 2)**: depends on T001 (`SCHEMA`); **blocks all user stories**.
- **US1 (Phase 3)**: after Foundational. Tests T003–T005 fail first, then T006–T008.
- **US2 (Phase 4)**: after Foundational. Tests T009–T010 fail first, then T011–T013.
- **US3 (Phase 5)**: after US1 (the smoke runs against a migrated staging copy).
- **US4 (Phase 6)**: after US1 (needs real ids) — operational, gated on evals + PO.
- **US5 (Phase 7)**: after US4 — operational, PO acts, **never in this session**.
- **Polish (Phase 8)**: after US1–US2.

### User Story Dependencies

- **US1**: independent after Foundational.
- **US2**: independent after Foundational (can proceed in parallel with US1).
- **US3**: depends on US1's migration (exercises it on staging).
- **US4**: depends on US1 (real ids).
- **US5**: depends on US4.

### Within Each User Story

- Tests (T003–T005, T009–T010) MUST fail before their implementation.
- `collapse_same_status` (T006) before `rebuild_drifted_tables` (T007) before the CLI (T008).
- `diff_live_schema` (T002) before the audit (T011), guard (T012) and deploy gate (T013).

### Parallel Opportunities

- T003, T004, T005 (US1 tests) can be written in parallel.
- T009, T010 (US2 tests) can be written in parallel.
- US1 (T006–T008) and US2 (T011–T013) can proceed in parallel after Foundational.

---

## Parallel Example: User Story 1 (tests-first)

```bash
# Write all three US1 tests together (they fail: no collapse/rebuild yet):
Task: "test_collapse_keeps_first_of_each_run in tests/test_schema_drift.py"
Task: "test_migration_verifies_counts_and_checksum in tests/test_schema_drift.py"
Task: "test_migration_idempotent in tests/test_schema_drift.py"
```

---

## Implementation Strategy

### MVP First (US1 only)

1. Complete Phase 1 (T001) + Phase 2 (T002).
2. Write US1 tests (T003–T005), confirm they FAIL.
3. Implement T006–T008, confirm the tests PASS.
4. **STOP and validate** US1 on a byte copy (quickstart steps 1–4).

### Incremental Delivery

1. Setup + Foundational → diff is correct.
2. US1 → migration collapses to `4,675`, ids real, Undo byte-identical (MVP).
3. US2 → audit/deploy gate + warn-and-serve guard.
4. US3 → staging smoke asserts non-null ids.
5. US4/US5 → operational, prod only after evals gate + PO sign-off.

---

## Notes

- [P] = different files, no dependency on incomplete tasks.
- The collapse uses `rowid` order (physical/chronological); the dry-run figure `504,845 → 4,675` is the acceptance number for `status_history`.
- The migration is **idempotent** and recorded in `migrations`; it must **not** run during the month-end freeze (FR-008).
- The guard **never** takes the app down (Principle XI); the deploy gate is the blocking safety net.
- US4/US5 touch prod — they are listed for completeness but are executed only after the evals gate and the PO's explicit action.
