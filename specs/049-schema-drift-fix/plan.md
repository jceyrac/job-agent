# Implementation Plan: Schema drift fix — Undo blocked on prod

**Branch**: `049-schema-drift-fix` | **Date**: 2026-12-06 | **Spec**: `specs/049-schema-drift-fix/spec.md`

**Input**: Feature specification from `/specs/049-schema-drift-fix/spec.md`

## Summary

Prod `status_history` drifted from the declared schema (`id INT`, not `INTEGER PRIMARY KEY AUTOINCREMENT`), so R1's Undo — which returns the `history_id` of the row it just wrote — always gets `null` and every `POST /undo` is refused. This spec adds a **one-shot rebuild migration** (per drifted table, ids in `rowid` order, one transaction, recorded, idempotent, backup + staging rehearsal first), a **schema-drift guard** so it can't silently recur, and fixes the **staging gap** (byte copy of the live DB). It also lists the **4 test-artefact rows** to delete after the migration, then re-runs the R1 DoD write test so the PO can switch `web_actions_enabled` on.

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

The **blocking** drift is `status_history.id`. The `notnull` drifts are cosmetic (the app already treats `user_id` as set); the `jobs` extra columns are harmless leftovers. The rebuild covers every drifted table, but only `status_history.id` is load-bearing for Undo.

## Constitution Check

- **IV (deterministic structure)** — PASS. The migration is deterministic (rowid-order id assignment); no LLM.
- **V (surgical)** — PASS. Two additions (`core/schema_drift.py` + a migration step) and the `core/storage.py` `_init_db` gains a guard call. No Undo/API/frontend change.
- **XI (migration, backup, flag, always operational)** — PASS. Backup first; staging rehearsal on a byte copy; idempotent; recorded in `migrations`; **not run during the month-end freeze**; the guard is the "fail loudly" safety net.
- **I, II, III, VI, VII, VIII, IX, X** — not implicated (no ingestion/LLM/scraper/user-space change).

## Project Structure

```text
core/
├── schema_drift.py        # NEW — declared-schema → live diff + guard + rebuild helper
├── storage.py             # + _init_db calls the drift guard (and the migration registry)
└── (unchanged elsewhere)

scripts/
├── schema_drift_audit.py  # NEW — dump/diff the live schema vs SCHEMA (read-only)
└── (unchanged elsewhere)

tests/
├── test_schema_drift.py   # NEW — idempotency, rowid-order ids, guard, byte-identical round-trip
└── (unchanged elsewhere)
```

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| `core/storage.py` is on the frozen list | The guard must run at startup inside `_init_db`, the only place that sees the live schema | A standalone CI-only check can't see the live prod DB at runtime |
| A schema rebuild (not expand/contract) | `CREATE TABLE IF NOT EXISTS` cannot fix an existing table; SQLite can't ALTER a column to `AUTOINCREMENT` | An expand/contract column add can't backfill `id` as the primary key |
