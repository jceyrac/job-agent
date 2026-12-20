# Data model — spec 058

All additive (Constitution XI). User space, keyed by `user_id` (Constitution X).

## interactions (existing table), two new nullable columns

- `interview_type TEXT` — `phone` | `video` | `onsite`; only on `type = 'interview'`; NULL elsewhere and on every existing row.
- `interview_round INTEGER` — `>= 1`; only on `interview`; NULL elsewhere and on every existing row.
- New `type` value `checked` (no schema change: `type` is free TEXT): direction `none`, outcome NULL, never changes status.

Migration: in `_migrate_application_lifecycle` Part A (idempotent, not recorded in `migrations`): PRAGMA `table_info(interactions)`, `ALTER TABLE ... ADD COLUMN` for each missing column; the same two columns in the `CREATE TABLE`. Applied to prod by the image's storage init during `deploy.sh` (PO's deploy go); `scripts/schema_drift_audit.py` must report no drift afterwards.

## status_batches (new)

Created before the job loop in its own transaction. `id TEXT PRIMARY KEY` (uuid4 hex), `user_id TEXT NOT NULL`, `outcome TEXT NOT NULL` (interviewing|offer|rejected|no_reply|withdrawn|no_change), `occurred_at TEXT NOT NULL` (the default date), `created_at TEXT NOT NULL`, `undone_at TEXT`. Index `(user_id, created_at DESC)`.

## status_batch_items (new)

`id INTEGER PRIMARY KEY AUTOINCREMENT`, `batch_id TEXT NOT NULL REFERENCES status_batches(id)`, `user_id TEXT NOT NULL`, `job_id TEXT NOT NULL`, `result TEXT NOT NULL` (`updated`|`skipped`), `reason TEXT`, `new_status TEXT`, `history_id INTEGER` (NULL when the status did not change), `interaction_id INTEGER`, `prev_status TEXT`, `prev_notes TEXT`, `prev_changed_at TEXT`, `had_row INTEGER`. Skipped items are kept for the response/audit and ignored by Undo.

## Derived read model (no table): tracked application

`job_id, title, company, location, status, status_changed_at, applied_at, last_news_at, interview_round` (count or stored round of the newest interview), assembled by `JobStorage.get_tracked_applications(...)`.

## State and validation rules

- One batch outcome maps to (status, event): interviewing = (`interviewing`, `interview_invited`); offer = (`offer`, `decision_received` positive); rejected = (`rejected`, `decision_received` negative, notes as given); no_reply = (`rejected`, `decision_received` negative, notes "No reply" plus any notes); withdrawn = (`withdrawn`, `withdrawn`); no_change = (unchanged, `checked`).
- A job is skipped (never half-written) when the transition is not allowed from its current status, the date is in the future, the date is before its application date, or the job is not found.
- Undo: newest non-undone batch of the user, within 60 minutes; per item the job must be unchanged since (newest `status_history` row is the item's, or for status-unchanged items the event still exists); otherwise that item is reported `changed since` and left alone.
- Event edit/delete keep the existing rule: `reconcile_lifecycle_status` after each; `checked` is ignored by the stage derivation.
