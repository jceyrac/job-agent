# Implementation Plan: Schema drift fix — Undo blocked on prod

**Branch**: `049-schema-drift-fix` | **Date**: 2026-12-06 | **Spec**: `specs/049-schema-drift-fix/spec.md`

**Input**: Feature specification from `/specs/049-schema-drift-fix/spec.md`

## Summary

Prod `status_history` drifted from the declared schema (`id INT`, not `INTEGER PRIMARY KEY AUTOINCREMENT`), so R1's Undo — which returns the `history_id` of the row it just wrote — always gets `null` and every `POST /undo` is refused. This spec adds a **one-shot rebuild migration** (per drifted table, ids in `rowid` order, one transaction, recorded, idempotent, backup + staging rehearsal first), a **non-blocking schema-drift guard** (deploy-gate audit + runtime warn-and-serve) so it can't silently recur, and corrects the **staging-gap** explanation (staging *did* reproduce the drift; the I1b hole hid it). It also lists the **4 test-artefact rows** to delete after the migration, then re-runs the R1 DoD write test so the PO can switch `web_actions_enabled` on. **Root cause (C1): the runaway was already fixed** — the `~504k` rows are residue, not an ongoing leak (see below).

## Technical Context

**Language/Version**: Python 3.11 (`core/`), SQLite (WAL).

**Primary Dependencies**: stdlib `sqlite3` only — no new dependency.

**Storage**: `data/jobs.db` (SQLite). The migration recreates drifted tables in place.

**Testing**: pytest (migration idempotency + byte-identical round-trip + the guard) + a scripted `before/after` row-count/column diff.

**Target Platform**: verva (Ubuntu server, Docker compose).

**Project Type**: operational migration + guard in the existing monorepo (`core/`).

**Performance Goals**: the rebuild must complete in one transaction within the deploy window (no month-end freeze).

**Constraints**: backup first; staging rehearsal (byte copy) before prod; idempotent; ids in `rowid` order; no Undo/API/frontend behaviour change.

**Scale/Scope**: ~504k `status_history` rows; 5–7 drifted tables; one guard.

## Drift audit results (prod snapshot vs fresh `_init_db`, 2026-12-06)

| Table | Drift |
|---|---|
| `status_history` | `id` `INT` (pk=0) vs `INTEGER` (pk=1); `changed_at`/`job_id`/`status`/`user_id` `notnull=0` vs `1`. **504,170 of 504,847 rows have `id=NULL`** (the 677 non-null predate ~2026-05-11) |
| `interactions` | `user_id` `notnull=0` vs `1` |
| `contacts` | `user_id` `notnull=0` vs `1` |
| `company_status_history` | `user_id` `notnull=0` vs `1` |
| `search_profiles` | `user_id` `notnull=0` vs `1` |
| `jobs` | extra columns `company_country`, `company_size`, `industry_sector` (present on prod, absent in fresh — moved to `companies`) |

The **blocking** drift is `status_history.id`. The `notnull` drifts are cosmetic (the app already treats `user_id` as set); the `jobs` extra columns are harmless leftovers (allowlisted, C3). The rebuild covers every drifted table, but only `status_history.id` is load-bearing for Undo.

## Root cause (cto C1) — the writer is already fixed

Profiling the 2026-12-06 prod snapshot (504,845 `status_history` rows, 882 distinct jobs):

| Signal | Result |
|---|---|
| Rows per day | **504,379 of 504,845 (99.9%) in a 5-day burst, 2026-05-30 → 06-03** (peak 164,241 on 06-03). Recent days: 2–4 rows/day — **no ongoing leak**. |
| Rows per job (top) | 1,828 / 1,828 / 916 / 916 / … / 915 (top ~20 all in the hundreds–thousands). |
| Dominant transition | **same-status repeats**: `archived→archived` 377,821, `applied→applied` 78,520, `expired→expired` 31,954, `rejected→rejected` 9,136 (vs `new↔archived` ping-pong only ~1.8k). |
| Timestamp clustering | **batches of 553 rows sharing one `changed_at` second, every ~4–5 s** (553 = the job_tracking rows without an application). |

**Writer**: two compounding bugs, **both fixed in commit `253e052`** ("hotfix: … DB bloat, duplicate keys", 2026-05-30 15:19 UTC, deployed to prod ~06-04):

1. **Phase 2.1 backfill** (`_init_db`) re-inserted every `job_tracking` row into `status_history` on **every** database open, with `COALESCE(prepared_at, datetime('now'))` — a fresh `changed_at` each time, defeating the `(job_id, status, changed_at)` unique index. This is the primary loop (the 553-row-per-open batches). Fixed by gating on `hist_count == 0`.
2. **`set_status`** inserted into `status_history` **unconditionally** (no `old_status != status` guard) — the secondary loop, one row per redundant re-write. Fixed by the `old_status != status` guard.

Regression test added: `tests/test_storage.py::test_set_status_same_status_writes_single_history_row` — three `set_status(job, "queued")` calls yield exactly **one** history row. Proven to reproduce: with the guard removed it fails `3 != 1`. (The backfill half is not separately testable on the current `user_id NOT NULL` schema — `INSERT OR IGNORE` now silently skips it — but it is dead code behind the `hist_count == 0` gate.)

**Clean-up decision (PO, 2026-12-06): collapse.** During the rebuild, collapse **consecutive same-status rows** per job (order by `rowid` — physical/chronological insertion order), keeping the **first row of each run**. Real status alternations (`new ↔ archived`) are preserved; only same-status repeats are dropped. **Dry run on the prod snapshot: `504,845 → 4,675`** (removed `500,170` consecutive same-status rows). Per-status kept: `archived` 2,471 · `new` 1,840 · `applied` 191 · `expired` 97 · `rejected` 33 · `ready` 22 · `queued` 20 · `saved` 1. The month-end batch, the Applications report and "status changed" dates all read this table, so only the collapsed first-row dates survive.

## Constitution Check

- **IV (deterministic structure)** — PASS. The migration is deterministic (rowid-order id assignment); no LLM.
- **V (surgical)** — PASS. Two additions (`core/schema_drift.py` + a migration step) and the `core/storage.py` `_init_db` gains a non-blocking guard call. No Undo/API/frontend change.
- **XI (migration, backup, flag, always operational)** — PASS. Backup first; staging rehearsal on a byte copy; idempotent; recorded in `migrations`; **not run during the month-end freeze**; the guard warns-and-serves (never takes the app down); the deploy sequence runs the migration **before** the audit gate, which aborts only if drift remains.
- **I, II, III, VI, VII, VIII, IX, X** — not implicated (no ingestion/LLM/scraper/user-space change).

## Project Structure

```text
core/
├── schema_drift.py        # NEW — derived declared schema (introspects a fresh SCHEMA DB) + diff + collapse + rebuild
├── storage.py             # + _init_db calls the guard (warn-and-serve, records/clears a config flag)
└── (unchanged elsewhere)

scripts/
├── schema_drift_audit.py  # NEW — dump/diff the live schema vs the derived SCHEMA (read-only, non-zero on drift)
├── migrate_schema_drift.py# NEW — one-shot rebuild migration (backup, rebuild+collapse, verify, record)
├── deploy.sh              # + release order: backup → stop writers → migrate → audit (abort only if drift remains) → switch
└── (unchanged elsewhere)

tests/
├── test_schema_drift.py   # NEW — collapse, counts+checksum, idempotence, rollback, NULL census, guard, audit
└── (unchanged elsewhere)
```

## Migration safety (cto C4–C7)

- **C4 — NULL census before tightening.** Count `NULL`s in `user_id`, `job_id`, `status`, `changed_at` per drifted table *before* rebuilding. Backfill `user_id` with the default user (as the 040 migration did); any other `NULL` is listed for the PO, never silently dropped.
- **C5 — maintenance window.** Stop `worker`, `agent` and the nightly cron during the rebuild; `api`/`tracker` stay up read-only (or are stopped for the few seconds it takes). Record the measured duration in the staging rehearsal.
- **C6 — verification script.** Before/after: row counts per table, plus a checksum of every non-`id` column ordered by `rowid` (or the new `id`). If C1 collapse is chosen, the expected count is computed in the dry run and must match.
- **C7 — test rows.** After the rebuild, find the 4 smoke rows by `job_id` + `changed_at` (release-A and R1), show them to the PO, then delete by id.

## Release order (evals V1/V2)

The deploy gate must **not** block this very release — prod drifts today, so an audit-first gate would abort before the migration can run. The deploy sequence (and the tasks) run in this order:

1. **backup** (the existing pre-deploy `backup_db.py` step);
2. **stop writers** — `worker`, `agent`, nightly cron (C5);
3. **migrate** — `scripts/migrate_schema_drift.py` from the **new** image against the live DB;
4. **audit** — `scripts/schema_drift_audit.py` must exit 0 (abort the deploy only if drift *remains*);
5. **switch containers**, then restart writers.

The migration is rehearsed first on a fresh byte copy (staging) with the before/after counts + duration recorded; a verification mismatch rolls back and the fallback is restoring the backup taken in step 1.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| `core/storage.py` is on the frozen list | The runtime guard must run at startup inside `_init_db`, the only place that sees the live schema — but it only warns-and-serves (no crash) | A standalone CI-only check can't see the live prod DB at runtime |
| A schema rebuild (not expand/contract) | `CREATE TABLE IF NOT EXISTS` cannot fix an existing table; SQLite can't ALTER a column to `AUTOINCREMENT` | An expand/contract column add can't backfill `id` as the primary key |
