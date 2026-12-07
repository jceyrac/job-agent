# Release notes — 049 schema-drift fix (2026-12-07)

Deployed SHA `304ad956a185ddec121c29b5692c73467aaeec17` to prod via `scripts/deploy.sh`.

## What changed

- **One-shot rebuild migration `schema_drift_rebuild_20261206`** (`scripts/migrate_schema_drift.py`):
  rebuilt the drifted tables to the declared schema and collapsed consecutive
  same-status `status_history` rows (per job, keeping the first of each run).
  - `status_history`: **504,847 → 4,677** (ids `1..4677`, real `INTEGER PRIMARY KEY`).
  - `interactions`/`contacts`/`company_status_history`/`search_profiles`: `user_id` tightened to `NOT NULL` (counts unchanged).
  - `jobs`: the three legacy columns (`company_country`/`company_size`/`industry_sector`) are **allowlisted**, not dropped.
- **Schema-drift guard** (`core/schema_drift.py` + `core/storage.py`): at startup, drift is logged and recorded in `config.schema_drift` (surfaced in `/v1/health`) without taking the app down. The derived declared schema has a single source (`core.storage.SCHEMA`).
- **Deploy gate** (`scripts/deploy.sh`): audit-first → stop `worker`+`agent` → migrate → audit (abort only if drift remains) → switch. `scripts/schema_drift_audit.py` exits non-zero on drift and refuses an empty/missing DB.
- **Smoke rows removed**: the 4 test-artefact `status_history` rows (release-A 12-04 and R1 12-06) plus 2 release-B rows (12-05) were deleted by id.

## What it fixes

R1's Undo was blocked in prod because `status_history.id` had drifted to a nullable
`INT` (NULL ids), so `history_id` was always null and `POST /undo` returned 422.
After the migration the write → Undo round-trip returns a non-null `history_id` and
restores byte-identical state.

## Known item (evals V7)

The collapse keeps **one historical `status_history` row with the legacy status
`saved`** (a value no longer in today's status list). It is intentionally kept as
history; the Applications report must not treat `saved` as an unknown/current status.

## Flag

`web_actions_enabled` switched **on** after the migration, parity and Undo checks.
