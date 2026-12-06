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

On the migrated copy, through the API: queue a job → capture `undo` (now a real `history_id`) → `POST /undo` → `status_history`, `interactions`, `job_tracking` byte-identical to before.

## 5. Guard fails loudly

On a copy with drift still present, `import`/startup raises (or `scripts/schema_drift_audit` exits non-zero). On a migrated/fresh DB it passes.

## 6. Test rows deleted (after the migration, prod only)

Delete the 4 rows by id and confirm no other row is touched.
