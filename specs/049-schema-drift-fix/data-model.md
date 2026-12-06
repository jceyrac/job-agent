# Data model — Schema drift fix (049)

No new table. The change is the **declared schema** (source of truth) and the **rebuild** of the drifted tables to match it.

## Declared schema (source of truth)

The `SCHEMA` in `_init_db` (and mirrored in `core/schema_drift.py`) is canonical. For each table it records: column name, type, `notnull`, default, primary-key, and the index list.

## Drifted tables → target (from the audit)

| Table | Rebuild to |
|---|---|
| `status_history` | `id INTEGER PRIMARY KEY AUTOINCREMENT`, `user_id/job_id/status/changed_at TEXT NOT NULL`, indexes `idx_status_history_job`, `idx_status_history_user`, `idx_status_history_unique` |
| `interactions` | `user_id TEXT NOT NULL` (id already INTEGER PRIMARY KEY — unchanged) |
| `contacts` | `user_id TEXT NOT NULL` |
| `company_status_history` | `user_id TEXT NOT NULL` |
| `search_profiles` | `user_id TEXT NOT NULL` |
| `jobs` | **allowlist** the extra `company_country`/`company_size`/`industry_sector` columns (moved to `companies`) — not dropped in this migration (cto C3); drop later via `DROP COLUMN` as a separate step |

## Migration record

A row in `migrations` (`name = "schema_drift_rebuild_20261206"` or similar) marks the migration applied, so it is idempotent — a re-run is a no-op.

## id assignment

`status_history.id` is assigned in `rowid` order: `1, 2, 3, …` following the table's physical order, which matches insertion/chronological order (no deletes on this append-only table).
