# Quickstart — Schema drift fix (049)

Validation scenarios, run on a byte copy of prod first (staging), never on the live DB.

## Prerequisites

- A byte copy of the live DB (the latest `scripts/backup_db.py` output is already a consistent byte copy — use it).
- The drift audit script: `python -m scripts.schema_drift_audit --db <copy>`.

## 1. Audit reproduces the drift (read-only)

```bash
python -m scripts.schema_drift_audit --db <copy>
# expect: status_history.id INT vs INTEGER PRIMARY KEY, plus the other diffs.
```

## 2. Migration rebuilds + is idempotent

```bash
python -m scripts.migrate_schema_drift --db <copy> --backup-dir /tmp
# then re-run: it must be a no-op (idempotent).
python -m scripts.schema_drift_audit --db <copy>
# expect: no diffs.
```

## 3. Row counts + non-id columns unchanged

The migration prints, per table, `before`/`after` row counts and a column diff; both must be identical (only `id` changes).

## 4. Undo round-trip is byte-identical

On the migrated copy, through the API: queue a job → capture `undo` (now a real, **non-null** `history_id` — assert it, cto C2) → `POST /undo` → `status_history`, `interactions`, `job_tracking` byte-identical to before.

## 5. Guard warns-and-serves, audit gates the deploy

On a copy with drift still present, startup **logs an error and keeps serving** (a `config` flag surfaces it in `/v1/health`); `scripts/schema_drift_audit` **exits non-zero** (the deploy script aborts before switching containers on that). On a migrated/fresh DB both are clean.

## 6. Test rows deleted (after the migration, prod only)

Delete the 4 rows by id and confirm no other row is touched.
