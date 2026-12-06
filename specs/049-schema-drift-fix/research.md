# Research — Schema drift fix (049)

Decisions behind the migration, the guard, and the staging fix.

## D1 — Why staging's green Undo didn't predict prod (and the fix)

- **Decision**: staging already copies the backup as a **byte copy** (`docker cp` of `scripts/backup_db.py` output, which uses `sqlite3.Connection.backup`), so its schema *is* prod's — including the `status_history.id INT` drift. Staging therefore **did** reproduce the drift: the PO archived and undid a job on staging on 2026-12-05 and it *worked*, because the staging build at the time (`8552a03`) still had the **I1b hole** — `history_id: null` skipped every check and restored `previous` blindly, so the drifted `id=NULL` never surfaced. I1b (`766727e`) closed that hole, and on prod the now-correct code refuses a null `history_id`. The staging gap was **verification**, not copying: a green Undo was never exercised against a drifted schema *and* the correct (I1b) code path together. Fix: keep the **staging Undo smoke step** in the release DoD and make it **assert a non-null `history_id`** (write→Undo on the byte copy), so a drifted schema can never hide behind a lenient build again.
- **Rationale**: a green staging Undo proves a green prod Undo only when it exercises the same schema *and* the same correct code path.
- **Alternatives considered**: (a) rebuild the staging DB through `_init_db` — rejected, hides the drift; (b) `cp` the live file directly — rejected, unsafe on a live WAL DB (the backup API is the consistent copy).

## D2 — The rebuild migration

- **Decision**: one migration that, for each drifted table, creates the table anew with the **declared** schema, copies every column **except** `id`, assigns `id` in `rowid` order (chronology preserved), recreates indexes, all inside **one transaction**, recorded in `migrations`, and **idempotent** (skips tables already matching the declared schema). Backup first; rehearse on staging (byte copy) before prod; **never during the month-end freeze**.
- **Rationale**: SQLite cannot ALTER a column to `AUTOINCREMENT`; rebuilding is the only way. `rowid` order keeps the `ORDER BY id` chronology that Undo and the Applications lists rely on.
- **Alternatives considered**: (a) a parallel `history_id` column without rebuilding — rejected, leaves the wrong `id` forever; (b) `VACUUM INTO` + swap — rejected, doesn't change the schema.

## D3 — The schema-drift guard (fail loudly without taking the app down)

- **Decision**: `core/schema_drift.py` holds the declared table/column/constraint map and computes the live-vs-declared diff. Two consumption points, neither of which silently fixes anything:
  - **Deploy gate (blocking)** — `scripts/deploy.sh` runs `scripts/schema_drift_audit.py` against the live DB *before* switching containers and aborts the deploy on any drift.
  - **Runtime guard (non-blocking)** — `_init_db` compares the live `sqlite_master` + `PRAGMA table_info` against the declared map and, on mismatch, logs an error and records the drift (a `config` key surfaced in `/v1/health`), then **keeps serving** (Principle XI: always operational). A drift found on a future deploy must not take down the API, the tracker and the nightly run together.
- The three legacy `jobs` columns (`company_country`, `company_size`, `industry_sector` — moved to `companies`) would trip a strict guard on day one, so they are **allowlisted with a comment** rather than dropped in this migration; rebuilding `jobs` (FKs, 2k+ rows, many readers) isn't worth the risk here. Drop them later via `DROP COLUMN` (SQLite ≥ 3.35, confirm the version on verva) as a separate step.
- **Rationale**: the drift went unnoticed for months precisely because nothing checked; but a startup crash is a worse failure than the drift itself.
- **Alternatives considered**: (a) auto-rebuild on drift — rejected (a destructive surprise); (b) CI-only check — rejected, can't see the live prod file at startup; (c) strict startup raise — rejected, violates Principle XI.

## D4 — Test rows

- **Decision**: after the migration gives real ids, delete the 4 rows by id (2 from the 2026-12-06 smoke on `ca464521db4d626d8178`, 2 from the 2026-12-04 release-A smoke) as a separate listed step. No other row is touched.
- **Rationale**: with NULL ids these rows couldn't be targeted precisely; the migration fixes that. PO approved.
