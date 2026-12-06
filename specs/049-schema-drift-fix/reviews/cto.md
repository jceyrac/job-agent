# cto review — 049 plan (`89b86ef`), 2026-12-06: **CHANGES REQUESTED**

The drift audit is the useful part: one real structural drift (`status_history.id`), `NOT NULL` gaps on `user_id` in five tables, and three legacy columns left on `jobs`. `interactions.id` is fine. But two findings in the plan change what we should do.

## Blocking

**C1 — 504,847 history rows is the real problem, not just the ids.** Prod has roughly 2–3k jobs. Half a million `status_history` rows (504,170 with `NULL` id, i.e. written since ~2026-05-11) means something writes status rows in a loop. Every writer I can see in `core/storage.py` (L2691 `set_status`, L3005 lifecycle, L3215 reconcile) only inserts when the status actually changes, so the source is a caller that flips statuses back and forth (e.g. a nightly expire/re-open, or a reconcile ping-pong), or a path outside `storage.py`.
Before migrating, the plan must:
- Profile the rows on a prod snapshot (read-only): rows per job (top 20), rows per day, the most common `status` sequences, and which jobs/days carry the bulk.
- Name the writer and fix it (a test that reproduces the loop).
- Let the PO decide the clean-up: keep everything, or collapse consecutive duplicates (same job, same status in a row) during the rebuild. Recommendation: collapse, keeping the first row of each run, with the before/after counts in the report. The month-end batch, the applications report and any "status changed" date read this table.
Rebuilding 500k rows of noise with fresh ids, without knowing why they exist, would carry the bug forward.

**C2 — The staging explanation doesn't hold.** `research.md` says the staging Undo "was never exercised against a drifted schema". It was: the PO archived and undid a job on staging on 2026-12-05, and it worked. The real reason: that staging build (`8552a03`) still had the **I1b hole**: `history_id: null` skipped every check and restored `previous` blindly. I1b (`766727e`) closed it, and on prod the now-correct code refuses. So staging *did* reproduce the drift, and our own bug hid it. Correct the research; keep the staging Undo smoke step in the DoD (a good addition), and make it assert a non-null `history_id`.

**C3 — Don't crash the app at startup on drift.** `_init_db` raising means a drift found on any future deploy takes down the API, the tracker and the nightly run together (Principle XI: always operational). Instead:
- the **deploy script** runs `scripts/schema_drift_audit.py` against the live DB *before* switching containers and aborts the deploy on drift;
- at runtime, `_init_db` logs an error and records the drift (e.g. in `/v1/health` or a config flag), but keeps serving.
Also: the three legacy `jobs` columns would trip a strict guard on day one. Either drop them in this migration (SQLite ≥ 3.35 `DROP COLUMN`, check the version on verva) or list them in an explicit allowlist with a comment. Recommendation: allowlist now, drop later; rebuilding `jobs` (FKs, 2k+ rows, many readers) isn't worth the risk here.

## Should fix

- **C4 — `NOT NULL` tightening can fail the rebuild.** Count rows with `NULL` in `user_id`, `job_id`, `status`, `changed_at` per table first. Backfill `user_id` with the default user (as the 040 migration did); anything else `NULL` is listed for the PO, not silently dropped.
- **C5 — Maintenance window.** Stop `worker`, `agent` and the nightly cron during the rebuild; `api`/`tracker` may stay up read-only or be stopped for the few seconds it takes. Record the duration measured in the staging rehearsal.
- **C6 — Verification script.** Before/after: row counts per table, and a checksum of every non-id column ordered by `rowid` (or by the new id). After collapse (if C1 decides so), the expected count is computed in the dry run and must match.
- **C7 — Test rows (step 5).** After the rebuild, find the 4 rows by `job_id` + `changed_at` from the release-A and R1 smokes, show them to the PO, delete by id. Fine as planned.

## Fine as is
- Ids assigned in `rowid` order, one transaction, recorded in `migrations`, idempotent, backup first, staging rehearsal, not during the month-end freeze.
- `web_actions_enabled` stays off until the R1 write → Undo test passes on prod.

**Next:** profile the 504k rows (C1) and correct C2/C3 in the plan; then a PO decision on the clean-up; then `/speckit-tasks`.

## Re-review `910e0b3`, 2026-12-06: **C1–C7 resolved, plan approved pending the PO's clean-up call**
- C1: the profile is convincing. 99.9 % of the rows were written 2026-05-30 → 06-03 in 553-row batches (one per DB open), by the Phase 2.1 backfill re-running with `datetime('now')`, plus the then-unguarded `set_status`. Both were fixed by hotfix `253e052`; the last six months write 2–4 rows a day. Residue, not a live leak. (My writer list missed the backfill; good catch.)
- Same-status repeats (archived→archived 377,821, applied→applied 78,520, …) carry no information: the status didn't change. Keeping the **first** row of each run keeps the earliest, i.e. the most truthful, date.
- The ~1.8k `new ↔ archived` alternations are real status changes as far as the table can tell; keep them.
- C2/C3 corrections and C4–C7 read right.
