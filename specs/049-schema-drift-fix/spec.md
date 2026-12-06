# Feature Specification: Schema drift fix — Undo blocked on prod

**Feature Branch**: `049-schema-drift-fix`

**Created**: 2026-12-06

**Status**: Draft

**Input**: cto review "Prod release 24c130b" (spec 047). The R1 Undo feature is blocked in prod because the `status_history` table drifted from the schema the code declares.

## Context (verified on the prod snapshot, 2026-12-06)

The prod SQLite DB was created long ago and has drifted from the schema `_init_db` declares. The critical drift: **`status_history.id` is a plain `INT` column on prod** (not `INTEGER PRIMARY KEY AUTOINCREMENT`), so the id is `NULL` — the audit found **504,170 of 504,847 rows have `id = NULL`** (the non-null 677 predate ~2026-05-11). R1's Undo returns the `history_id` of the row it just wrote, so on prod it is always `null` and every `POST /undo` is refused (422).

Nothing else reads `status_history.id` (the cv_agent's archive and the event PATCH/DELETE endpoints don't), so R0 and the read-only R1 screens are unaffected. `web_actions_enabled` stays **off** until this is fixed.

The drift was missed because: the Undo tests ran against a **fresh** `_init_db` DB (correct schema), and although staging is a byte copy of a backup (so it *does* carry the `id INT` drift), the staging Undo smoke at the time ran on build `8552a03`, which still had the **I1b hole** (`history_id: null` skipped every check) — so the drift never surfaced.

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Undo works on prod after the migration (Priority: P1)

The operator runs the rebuild migration, then a write→Undo round-trip through the API leaves the job byte-identical.

**Why this priority**: this is the whole reason for the fix — the R1 release is blocked without it.

**Independent Test**: on the staging rehearsal (a byte copy of prod), run the migration, then queue + Undo a job via the API; `status_history`, `interactions` and `job_tracking` are byte-identical to before, and the new `status_history` row has a real non-null integer id.

**Acceptance Scenarios**:
1. **Given** a drifted prod snapshot, **When** the migration runs, **Then** every drifted table matches the declared schema, every row keeps its non-id columns unchanged, and ids are assigned in `rowid` order (chronology preserved).
2. **Given** a migrated DB, **When** a job is queued then Undone via the API, **Then** the Undo succeeds (200) and the job is byte-identical to before.

### User Story 2 — Drift is detected loudly, never silently (Priority: P1)

The audit lists every table difference; a deploy-time check aborts on drift, and a runtime guard warns (and keeps serving) when a live table's schema differs from the declared schema.

**Why this priority**: the drift went unnoticed for months because nothing checked for it.

**Independent Test**: the deploy-time drift audit exits non-zero on a drifted DB and passes on a fresh one; the runtime guard records the drift (surfaced in `/v1/health`) without crashing startup.

### User Story 3 — Staging is a byte copy of the live DB (Priority: P1)

Staging reproduces prod exactly, so a green staging Undo genuinely proves a green prod Undo.

**Why this priority**: the staging gap is why the bug shipped.

**Independent Test**: the staging DB's `status_history.id` column is `INT` before the migration and `INTEGER PRIMARY KEY` after, matching prod.

### User Story 4 — Remove the test-artefact rows (Priority: P2)

After the migration (ids are real), the 4 test rows are deleted precisely.

**Why this priority**: they are smoke-test noise (the E3 lesson); with real ids they can be deleted exactly.

**Independent Test**: the 4 rows (2 from today's smoke on `ca464521db4d626d8178`, 2 from the 2026-12-04 release-A smoke) are gone and no other row is touched.

### User Story 5 — Re-run the R1 DoD and switch the flag on (Priority: P2)

After the migration + rehearsal, the R1 DoD write test passes on prod, and the PO switches `web_actions_enabled` on.

**Why this priority**: it closes the loop on release R1.

**Independent Test**: the write→Undo round-trip succeeds on prod through the API; the PO flips the flag and the R1 write UI appears.

## Requirements *(mandatory)*

### Functional Requirements
- **FR-001**: A rebuild migration recreates each drifted table with the declared schema, assigning ids in `rowid` order (chronology preserved), recreating indexes, in one transaction, recorded in the `migrations` table, and idempotent (re-running is a no-op).
- **FR-002**: A backup is taken before the migration, and the migration is rehearsed on a byte copy of prod (staging) before it runs on prod.
- **FR-003**: For each drifted table, the migration verifies the row count and a checksum of every non-id column (ordered by `rowid`/new id) are identical before/after (a script output and a test).
- **FR-004**: A deploy-time drift check aborts the deploy on drift, and a runtime guard logs + records the drift (surfaced in `/v1/health`) without taking the app down; the three legacy `jobs` columns are allowlisted.
- **FR-005**: The drift audit compares every table's columns, constraints and indexes on a prod snapshot against a fresh `_init_db` DB, and the result is recorded.
- **FR-006**: Staging copies the live DB as a byte copy (no dump/rebuild), so it reproduces prod schema drift.
- **FR-007**: The 4 test-artefact rows are located by `job_id` + `changed_at` (release-A and R1 smokes), shown to the PO, then deleted precisely by their now-non-null ids, as a listed step after the migration.
- **FR-008**: The migration does not run during the month-end freeze.
- **FR-009**: During the rebuild, `status_history` collapses **consecutive same-status rows** per job (ordered by `rowid`, keeping the first row of each run) — a deterministic dry run computes the expected count (`504,845 → 4,675`) and the rebuild must match it.

### Key Entities
- **Declared schema** (`SCHEMA` in `_init_db`) — the source of truth.
- **Drifted tables** — `status_history` (`id` INT vs INTEGER PRIMARY KEY; `changed_at`/`job_id`/`status`/`user_id` notnull 0 vs 1), `interactions`/`contacts`/`company_status_history`/`search_profiles` (`user_id` notnull 0 vs 1), `jobs` (three extra columns allowlisted: `company_country`, `company_size`, `industry_sector`).
- **Migration record** (`migrations` table) — what has been applied.

### Out of scope
- Any change to Undo/API/frontend behaviour.
- Catalogue data normalization (e.g. the Turkey/Türkiye country fix, spec 047 X4).
- The month-end batch.

## Success Criteria *(mandatory)*
- **SC-001**: After the migration, every drifted table matches the declared schema, and the drift guard passes.
- **SC-002**: The write→Undo round-trip on the migrated DB leaves `status_history`, `interactions` and `job_tracking` byte-identical (row counts and values).
- **SC-003**: The migration is idempotent — running it twice leaves the DB unchanged.
- **SC-004**: The staging rehearsal reproduces the drift before the fix and the migration resolves it, so staging now proves prod.
- **SC-005**: The R1 DoD write test passes on prod after the fix, and `web_actions_enabled` can be switched on.

## Assumptions
- `sqlite3.Connection.backup` (already used by `scripts/backup_db.py`) produces a byte-for-byte copy including schema — confirmed by the audit (the backup showed the same `id INT` schema as prod).
- The `migrations` table already exists (spec 039) and records applied migrations.
- The declared schema in `_init_db` is correct; the live tables are the ones that drifted.
