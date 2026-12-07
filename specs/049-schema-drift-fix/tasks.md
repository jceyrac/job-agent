# Tasks: Schema drift fix — Undo blocked on prod

**Input**: Design documents from `/specs/049-schema-drift-fix/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, quickstart.md

**Tests**: test-first (TDD) — the named test areas below (collapse rule, counts + checksum verification, idempotence, rollback, NULL census, deploy-time drift check) are written to **FAIL** before their implementation.

**Organization**: grouped by user story; each story independently testable.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: parallel (different files, no dependency on incomplete tasks)
- **[Story]**: maps to a spec user story (US1–US5)
- Exact file paths in every description.

## Path Conventions

- `core/schema_drift.py` — derived declared schema + diff + collapse + rebuild (new)
- `scripts/schema_drift_audit.py` — read-only drift audit CLI (new)
- `scripts/migrate_schema_drift.py` — one-shot rebuild migration CLI (new)
- `core/storage.py` — `_init_db` gains the warn-and-serve guard call
- `scripts/deploy.sh` — gains the release-order migration → audit → switch sequence
- `tests/test_schema_drift.py` — the test-first suite (new)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: The single source of truth — derived, not hand-copied (V3).

- [ ] T001 Create `core/schema_drift.py` whose declared schema is **derived**: run `core.storage.SCHEMA` on a fresh `:memory:` SQLite DB and introspect it (`sqlite_master`, `PRAGMA table_info`, `PRAGMA index_list`) into a declared map. Only the `ALLOWLIST` (the three legacy `jobs` columns `company_country`/`company_size`/`industry_sector`) is hand-written — never a second copy of the schema.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The live-vs-declared diff, shared by the audit (US2), the guard (US2) and the migration's "what to rebuild" decision (US1).

**⚠️ CRITICAL**: no user-story work starts before the diff is correct.

- [ ] T002 Implement `diff_live_schema(conn)` in `core/schema_drift.py` — compare the live `sqlite_master` + `PRAGMA table_info` + `PRAGMA index_list` against the derived declared map and return a list of drift dicts (column `type`/`notnull`/`pk` mismatches, missing/extra columns, missing indexes); `ALLOWLIST`ed columns are never flagged.

**Checkpoint**: `diff_live_schema` reports `status_history.id` (`INT` vs `INTEGER PRIMARY KEY`), the five `user_id notnull` gaps, and does **not** report the three `jobs` columns.

---

## Phase 3: User Story 1 — Undo works on prod after the migration (Priority: P1) 🎯 MVP

**Goal**: the one-shot rebuild migration (rebuild drifted tables, collapse `status_history`, verify counts + checksum, idempotent, rollback on mismatch) so a write→Undo round-trip on a migrated DB is byte-identical.

**Independent Test**: on a drifted snapshot copy, run the migration; every drifted table matches the derived schema, `status_history` ids are `1..N` in `rowid` order and collapsed to `4,675` rows; a queue→Undo round-trip leaves `status_history`/`interactions`/`job_tracking` byte-identical.

### Tests for User Story 1 (write FIRST, must FAIL) ⚠️

- [ ] T003 [P] [US1] `test_collapse_keeps_first_of_each_run` in `tests/test_schema_drift.py` — feed `collapse_same_status` rows with consecutive same-status repeats (`archived,archived,archived`) and real alternations (`new,archived,new`); assert only the first of each same-status run survives and the alternations are all kept. FAILS: `collapse_same_status` doesn't exist yet.
- [ ] T004 [P] [US1] `test_migration_non_collapse_tables_identical` in `tests/test_schema_drift.py` — for every drifted table **except** `status_history`, assert before/after row counts and a non-`id` checksum (ordered by `rowid`/new `id`) are identical. FAILS: `rebuild_drifted_tables` doesn't exist yet.
- [ ] T005 [P] [US1] `test_migration_status_history_matches_collapse` in `tests/test_schema_drift.py` — assert the post-migration `status_history` equals `collapse_same_status(before)` exactly (same rows, same order, same values), and its count equals the dry-run figure `4,675` (+ any rows written since the snapshot). FAILS: migration doesn't exist yet.
- [ ] T006 [P] [US1] `test_migration_idempotent` in `tests/test_schema_drift.py` — run the rebuild twice; the second run is a no-op (byte-identical, `migrations` records the migration exactly once). FAILS: migration doesn't exist yet.
- [ ] T007 [P] [US1] `test_migration_rolls_back_on_mismatch` in `tests/test_schema_drift.py` — force a verification mismatch (e.g. monkeypatch the checksum) and assert the transaction rolls back, leaving the DB byte-identical to before (no half-committed rebuild). FAILS: migration doesn't exist yet.
- [ ] T008 [P] [US1] `test_null_census_reported_not_dropped` in `tests/test_schema_drift.py` — a drifted fixture with `NULL` in `job_id`/`status`/`changed_at` makes the migration **report** those rows and **stop** for a PO decision (not silently drop them); `NULL` `user_id` is backfilled to the default user and does not stop. FAILS: census not implemented yet.

### Implementation for User Story 1

- [ ] T009 [US1] Implement `collapse_same_status(rows)` in `core/schema_drift.py` — per job, order by `rowid`, keep the first row of each same-status run (real `new↔archived` alternations preserved).
- [ ] T010 [US1] Implement `rebuild_drifted_tables(conn, *, collapse=True)` in `core/schema_drift.py` — one transaction: for each drifted table recreate it with the derived schema (ids in `rowid` order); `status_history` collapses same-status runs; backfill `user_id` = default user; a NULL census (C4) reports any non-`user_id` `NULL` and **aborts** for the PO, never silently drops; verify row counts + non-`id` checksum (C6); roll back on any mismatch.
- [ ] T011 [US1] Implement `scripts/migrate_schema_drift.py` CLI (`--db`, `--backup-dir`, `--dry-run`) — take a backup first, run `rebuild_drifted_tables`, print before/after counts, record `schema_drift_rebuild_20261206` in `migrations`; idempotent (a re-run is a no-op).

**Checkpoint**: US1 works independently — migration collapses to `4,675`, ids real, round-trip byte-identical, rollback + NULL census safe.

---

## Phase 4: User Story 2 — Drift is detected loudly, never silently (Priority: P1)

**Goal**: the read-only audit CLI + the runtime warn-and-serve guard (with flag clear) + the release-order deploy sequence.

**Independent Test**: the audit exits non-zero on a drifted DB and zero on a fresh/migrated one; opening a drifted DB through `JobStorage` logs + records a drift flag without crashing (and clears it once clean); `scripts/deploy.sh` aborts only if the audit still fails **after** the migration step.

### Tests for User Story 2 (write FIRST, must FAIL) ⚠️

- [ ] T012 [P] [US2] `test_audit_exits_nonzero_on_drift` in `tests/test_schema_drift.py` — run `scripts/schema_drift_audit.py --db <drifted>` and assert a non-zero exit + the `status_history.id` diff on stdout; a fresh DB exits zero. FAILS: audit script doesn't exist yet.
- [ ] T013 [P] [US2] `test_guard_warns_does_not_raise` in `tests/test_schema_drift.py` — `JobStorage(<drifted>)` succeeds (no raise) and records a `config` drift flag (e.g. `schema_drift`); `JobStorage(<fresh>)` records no flag. FAILS: `_init_db` doesn't call the guard yet.
- [ ] T014 [P] [US2] `test_guard_flag_clears_when_clean` in `tests/test_schema_drift.py` — a `config` drift flag set on a drifted DB is **cleared** once a later open finds no drift, so `/v1/health` doesn't stay red after the fix. FAILS: flag-clear not implemented yet.

### Implementation for User Story 2

- [ ] T015 [US2] Implement `scripts/schema_drift_audit.py` CLI (`--db`) — print the `diff_live_schema` result, exit non-zero on any drift (read-only, stdlib only).
- [ ] T016 [US2] Wire the guard into `core/storage.py::_init_db` — after migrations, call `diff_live_schema`; on drift log an error and `set_config` a drift flag (surfaced in `/v1/health`), and **clear** the flag when no drift is found, **keep serving** (cto C3, evals V6).
- [ ] T017 [US2] Add the release-order sequence to `scripts/deploy.sh` — (1) pre-deploy backup (already present), (2) stop `worker`/`agent`/cron (C5), (3) run `scripts/migrate_schema_drift.py` from the **new** image against the live DB, (4) run `scripts/schema_drift_audit.py` and **abort only if it still exits non-zero after the migration**, (5) switch containers, (6) restart writers (evals V1).

**Checkpoint**: US2 works independently — drift is loud (audit/deploy) but never fatal at runtime, and the deploy gate runs the migration first.

---

## Phase 5: User Story 3 — Staging is a byte copy of the live DB (Priority: P1)

**Goal**: staging reproduces prod schema (so a green staging Undo proves a green prod Undo), with a non-null `history_id` assertion.

**Independent Test**: the staging DB's `status_history.id` is `INT` before the migration and `INTEGER PRIMARY KEY` after; a staging write→Undo returns a non-null `history_id`.

- [ ] T018 [US3] Verify `scripts/staging.sh` step 4 already copies the latest backup byte-for-byte (no dump/rebuild); add the **staging Undo smoke** to the release DoD — a scripted write→Undo through the staging API that **asserts a non-null `history_id`** (cto C2), so a lenient build can't hide the drift again.

**Checkpoint**: US3 works independently — staging schema equals prod schema, and the smoke asserts non-null ids.

---

## Phase 6: User Story 4 — Remove the 4 test-artefact rows (Priority: P2)

**Goal**: delete the smoke rows precisely once ids are real.

**Independent Test**: the 4 rows are gone and no other row is touched.

- [ ] T019 [US4] Operational step — after the migration gives real ids, locate the 4 rows by `job_id` + `changed_at` (2 from the 2026-12-04 release-A smoke, 2 from the 2026-12-06 R1 smoke), show them to the PO, delete by id. **Staging first; prod only after the evals gate + PO sign-off.**

---

## Phase 7: User Story 5 — Re-run the R1 DoD and switch the flag on (Priority: P2)

**Goal**: close the loop on R1.

**Independent Test**: the write→Undo round-trip passes on prod through the API; the PO flips `web_actions_enabled`.

- [ ] T020 [US5] Operational step — re-run the R1 DoD write test (queue → Undo byte-identical) on prod through the API; then the **PO** switches `web_actions_enabled` on. **Do not run in this session; prod is not changed until the PO acts.**

---

## Phase 8: Release orchestration (evals V2 — who runs the migration)

**Purpose**: the migration is actually executed, rehearsed, and recoverable — not just built.

- [ ] T021 [P] Rehearse on a fresh byte copy (staging): audit shows the drift → run `scripts/migrate_schema_drift.py` → counts/checksum report → audit exits 0 → Undo smoke with non-null `history_id`. Record the measured duration (cto C5) and the collapsed count `504,845 → 4,675` in the report.
- [ ] T022 Prod run (after the PO's go): confirm we are outside the month-end freeze (FR-008), backup, stop `worker`/`agent`/cron, migrate, verify counts/checksum, audit (exit 0), restart writers, re-run the DoD. Report before/after counts. **Prod only after the evals gate + PO sign-off.**

---

## Phase 9: Polish & Cross-Cutting Concerns

- [ ] T023 [P] Run `specs/049-schema-drift-fix/quickstart.md` end-to-end on a byte copy (audit reproduces drift → migration idempotent → collapse + checksum correct → Undo byte-identical → guard warns-and-serves, audit non-zero).
- [ ] T024 [P] Write the release note: migration `schema_drift_rebuild_20261206`, the guard + deploy gate, and a note that the collapse keeps one historical `status_history` row with the legacy status `saved` (not in today's list) so the Applications report doesn't trip on it (evals V7).

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependencies.
- **Foundational (Phase 2)**: depends on T001 (derived schema); **blocks all user stories**.
- **US1 (Phase 3)**: after Foundational. Tests T003–T008 fail first, then T009–T011.
- **US2 (Phase 4)**: after Foundational. Tests T012–T014 fail first, then T015–T017.
- **US3 (Phase 5)**: after US1 (the smoke runs against a migrated staging copy).
- **US4 (Phase 6)**: after US1 (needs real ids) — operational, gated on evals + PO.
- **US5 (Phase 7)**: after US4 — operational, PO acts, **never in this session**.
- **Release (Phase 8)**: after US1–US2. Rehearsal (T021) before the prod run (T022).
- **Polish (Phase 9)**: after US1–US2.

### User Story Dependencies

- **US1**: independent after Foundational.
- **US2**: independent after Foundational (can proceed in parallel with US1).
- **US3**: depends on US1's migration.
- **US4**: depends on US1 (real ids).
- **US5**: depends on US4.
- **Release**: depends on US1 + US2.

### Within Each User Story

- Tests (T003–T008, T012–T014) MUST fail before their implementation.
- `collapse_same_status` (T009) before `rebuild_drifted_tables` (T010) before the CLI (T011).
- `diff_live_schema` (T002) before the audit (T015), guard (T016) and deploy sequence (T017).

### Parallel Opportunities

- T003–T008 (US1 tests) can be written in parallel.
- T012–T014 (US2 tests) can be written in parallel.
- US1 (T009–T011) and US2 (T015–T017) can proceed in parallel after Foundational.
- T021 (staging rehearsal) and T023/T024 (polish) are independent of each other.

---

## Parallel Example: User Story 1 (tests-first)

```bash
# Write all six US1 tests together (they fail: no collapse/rebuild yet):
Task: "test_collapse_keeps_first_of_each_run in tests/test_schema_drift.py"
Task: "test_migration_non_collapse_tables_identical in tests/test_schema_drift.py"
Task: "test_migration_status_history_matches_collapse in tests/test_schema_drift.py"
Task: "test_migration_idempotent in tests/test_schema_drift.py"
Task: "test_migration_rolls_back_on_mismatch in tests/test_schema_drift.py"
Task: "test_null_census_reported_not_dropped in tests/test_schema_drift.py"
```

---

## Implementation Strategy

### MVP First (US1 only)

1. Complete Phase 1 (T001) + Phase 2 (T002).
2. Write US1 tests (T003–T008), confirm they FAIL.
3. Implement T009–T011, confirm the tests PASS.
4. **STOP and validate** US1 on a byte copy (quickstart steps 1–4).

### Incremental Delivery

1. Setup + Foundational → diff is correct (derived, single source).
2. US1 → migration collapses to `4,675`, ids real, Undo byte-identical, rollback + NULL census safe (MVP).
3. US2 → audit CLI + warn-and-serve guard (flag clears) + release-order deploy sequence.
4. US3 → staging smoke asserts non-null ids.
5. Release → rehearse on staging (T021), then prod run (T022) after the PO's go.
6. US4/US5 → operational, prod only after the evals gate + PO sign-off.

---

## Notes

- [P] = different files, no dependency on incomplete tasks.
- The collapse uses `rowid` order (physical/chronological); the dry-run figure `504,845 → 4,675` is the acceptance number for `status_history`.
- The migration is **idempotent**, recorded in `migrations`, and rolls back on a verification mismatch; it must **not** run during the month-end freeze (FR-008).
- The guard **never** takes the app down (Principle XI); the deploy sequence runs the migration **before** the audit gate (V1).
- The declared schema is **derived** from `core.storage.SCHEMA` (single source), never hand-copied (V3).
- US4/US5/Release touch prod — listed for completeness, executed only after the evals gate and the PO's explicit action.
