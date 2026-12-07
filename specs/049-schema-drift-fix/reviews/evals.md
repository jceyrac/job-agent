# evals — 049 gate, loop 1 (`efc57eb`), 2026-12-06: **FAIL — fix V1–V4, then re-run**

Checked: FR-001–FR-009 and SC-001–SC-005 against `tasks.md`; cto C1–C7 against the plan. Dry run (504,845 → 4,675 rows) and the per-status split add up.

## Blocking

**V1 — The deploy gate would block this very release.** T013 makes `deploy.sh` abort on drift *before* switching containers. Prod drifts today, so deploying 049 aborts before the migration can run. Define the release order in the tasks and in `deploy.sh`:
backup → stop writers (C5) → run `scripts/migrate_schema_drift.py` from the **new** image against the live DB → audit (must exit 0) → switch containers. The gate only aborts if the audit still fails *after* the migration step.

**V2 — No task runs the migration.** T008 builds the CLI; T015/T016 cover the test rows and the flag. Nothing schedules the staging rehearsal or the prod run. Add operational tasks:
- **Staging rehearsal** on a fresh byte copy: audit shows the drift → migrate → counts/checksum report → audit exits 0 → Undo smoke with non-null `history_id`. Record the duration (C5).
- **Prod run**, after the PO's go: confirm we're outside the month-end freeze (FR-008), backup, stop `worker`/`agent`/cron, migrate, verify, audit, restart, DoD. Report the counts.
- **Rollback**: on any verification mismatch the transaction rolls back; the documented fallback is restoring the backup taken in the same run. Test that a forced mismatch leaves the DB unchanged.

**V3 — Two copies of the schema.** T001 hand-copies `_init_db`'s `SCHEMA` into `core/schema_drift.py` "mirroring it exactly". That's a third place for the schema to drift. Derive the declared schema instead: run the existing `SCHEMA` script on an in-memory SQLite DB and introspect it (`sqlite_master`, `PRAGMA table_info`, index list). That is literally "compare against a fresh `_init_db`" (FR-005). Only the `ALLOWLIST` stays hand-written.

**V4 — The checksum test contradicts the collapse.** T004 asserts the non-id checksum is identical before/after, but the collapse removes rows from `status_history`. Split it:
- tables without collapse: identical counts and checksum;
- `status_history`: the after-set equals `collapse_same_status(before)` exactly (same rows, same order, same values), and the count matches the dry run, plus any rows written since the snapshot.

## Should fix

- **V5 — NULL census (C4) as a test.** T007 backfills `user_id`; add a test that rows with `NULL` in `job_id`, `status` or `changed_at` are **reported** and stop the migration for a PO decision, not dropped silently.
- **V6 — Guard flag clears.** T010/T012: when a later open finds no drift, the `schema_drift` config flag is cleared, so `/v1/health` doesn't stay red after the fix.
- **V7 — Legacy value.** The collapse keeps one row with status `saved`, which isn't in today's status list. Fine to keep as history; note it in the release note so the Applications report doesn't trip on it.

## Loop 2 (`650d4be`), 2026-12-07: **PASS → implementation (T001–T020) and the staging rehearsal (T021) may start; T022 (prod) waits for the PO's go**
V1 release order in `plan.md`/`quickstart.md`/`deploy.sh` task ✅ · V2 T021/T022 + rollback test T007 ✅ · V3 schema derived from `core.storage.SCHEMA` (T001) ✅ · V4 split T004/T005 ✅ · V5 T008 ✅ · V6 T014 ✅ · V7 T024 ✅.
For T022: run it on a weekday well before the month-end freeze, and report the T021 duration first so the PO knows how long the app is read-only.

## Coverage after fixes (expected)
FR-001 T007/T008 · FR-002 V2 · FR-003 T004/V4 · FR-004 T010–T013/V1 · FR-005 T001–T002/V3 · FR-006 T014 · FR-007 T015 · FR-008 V2 · FR-009 T003/T006 · SC-001 audit after V2 · SC-002 T016 + staging smoke · SC-003 T005 · SC-004 V2 rehearsal · SC-005 T016.
