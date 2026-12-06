# Research — Schema drift fix (049)

Decisions behind the migration, the guard, and the staging fix.

## D1 — Why staging missed the drift (and the fix)

- **Decision**: staging already copies the backup as a **byte copy** (`docker cp` of `scripts/backup_db.py` output, which uses `sqlite3.Connection.backup`), so its schema *is* prod's. The gap was **verification**, not copying: the Undo tests ran against a **fresh** `_init_db` DB (correct `id INTEGER PRIMARY KEY`), and the staging Undo was never exercised against a drifted schema — the PO's visual pass covered the archive/queue UI, not the `history_id` round-trip. Fix: add a **staging Undo smoke step** (write→Undo on the byte copy) to the release DoD, and add the drift guard so a drifted staging/prod fails loudly at startup.
- **Rationale**: a green staging Undo must actually prove a green prod Undo; the only way is to exercise the same schema.
- **Alternatives considered**: (a) rebuild the staging DB through `_init_db` — rejected, hides the drift; (b) `cp` the live file directly — rejected, unsafe on a live WAL DB (the backup API is the consistent copy).

## D2 — The rebuild migration

- **Decision**: one migration that, for each drifted table, creates the table anew with the **declared** schema, copies every column **except** `id`, assigns `id` in `rowid` order (chronology preserved), recreates indexes, all inside **one transaction**, recorded in `migrations`, and **idempotent** (skips tables already matching the declared schema). Backup first; rehearse on staging (byte copy) before prod; **never during the month-end freeze**.
- **Rationale**: SQLite cannot ALTER a column to `AUTOINCREMENT`; rebuilding is the only way. `rowid` order keeps the `ORDER BY id` chronology that Undo and the Applications lists rely on.
- **Alternatives considered**: (a) a parallel `history_id` column without rebuilding — rejected, leaves the wrong `id` forever; (b) `VACUUM INTO` + swap — rejected, doesn't change the schema.

## D3 — The schema-drift guard

- **Decision**: `core/schema_drift.py` holds the declared table/column/constraint map; `_init_db` compares the live `sqlite_master` + `PRAGMA table_info` against it and **raises** on any mismatch (fail loudly at startup). A read-only `scripts/schema_drift_audit.py` prints the same diff for CI/ops. The guard is always-on in dev and prod; it does not silently "fix" anything.
- **Rationale**: the drift went unnoticed for months precisely because nothing checked. The guard turns silent drift into a loud failure.
- **Alternatives considered**: (a) auto-rebuild on drift — rejected (a destructive surprise); (b) CI-only check — rejected, can't see the live prod file at startup.

## D4 — Test rows

- **Decision**: after the migration gives real ids, delete the 4 rows by id (2 from the 2026-12-06 smoke on `ca464521db4d626d8178`, 2 from the 2026-12-04 release-A smoke) as a separate listed step. No other row is touched.
- **Rationale**: with NULL ids these rows couldn't be targeted precisely; the migration fixes that. PO approved.
