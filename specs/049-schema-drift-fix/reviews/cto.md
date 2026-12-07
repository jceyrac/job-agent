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

---
# Implementation review — `0e5db8d` (T001–T021), 2026-12-07: **CHANGES REQUESTED before T022**

The core work is good: schema derived from `SCHEMA` (no copy), per-job collapse, NULL census, rollback, warn-and-serve guard, 909 tests. The rehearsal numbers (0.98 s, 504,845 → 4,675, audit 0, idempotent, non-null `history_id`) are what we wanted. The problem is the `deploy.sh` step, which the rehearsal didn't exercise (E2: `deploy.sh` is never run by staging).

## Blocking

**M1 — `deploy.sh` would migrate an empty volume, not prod.** It runs `docker run -v job_data:/app/data …`. In `docker-compose.yml`, `job_data` has no explicit `name:`, so Compose's real volume is `<project>_job_data` (e.g. `job-agent_job_data`). A plain `docker run -v job_data:…` creates and mounts a **new, empty** volume called `job_data`. The migration then runs on a missing/fresh DB, the audit passes on that fresh DB, and the deploy carries on with prod still drifted, silently.
Fix:
- Use Compose so the right volume is mounted: `docker compose run --rm --no-deps tracker python -m scripts.migrate_schema_drift …` (same for the audit).
- Pass `JOB_AGENT_REQUIRE_DB=1`, and make both scripts refuse to run when the DB file is missing or has no `jobs` rows.
- Before T022, **dry-run the new `deploy.sh` section on verva** with `--dry-run` for the migration, and show the volume it mounted (`docker volume inspect`) and the row counts it read. They must be prod's (504,845 history rows).

**M2 — Only the worker is stopped (C5).** Also stop `agent` and make sure no nightly run starts during the step (the cron job must skip or wait while the migration holds the DB). `api`/`tracker` can stay up: SQLite locking makes their writes wait for the ~1 s transaction.

## Should fix
- **M3 — Undo smoke through the API.** The rehearsal called `set_status_with_undo`/`undo_status_change` directly. T014/T021 asked for write → Undo through the staging API (the path the app uses). Run it once on staging after the migration, via `PUT /status` + `POST /undo`, and assert the non-null `history_id` and byte-identical rows.
- **M4 — Migration on every deploy.** It's idempotent, so fine to keep in `deploy.sh`, but log "no drift — nothing to do" clearly so future deploys aren't confusing, and skip stopping the writers when the audit already exits 0.

**Next:** fix M1–M4, rerun the staging rehearsal through `staging.sh` + the API, then dry-run the `deploy.sh` section on verva (M1). Then T022 with the PO's go.

## Re-review `ef2adb2`, 2026-12-07: **M1–M4 fixed → T022 may run with the PO's go**
- M1 confirmed on verva: both `job-agent_job_data` (the live one, mounted by `job-tracker`) and a stray `job_data` volume exist, so the old step would have hit the wrong one. `deploy.sh` now uses `docker compose run --rm --no-deps tracker`; the dry-run read prod's counts (504,847 history rows, 3,064 jobs) and the 10 drifts. Scripts refuse a missing or empty DB.
- M2 `worker` + `agent` stopped; M3 write → Undo through the staging API with `history_id` 4677 and a byte-identical restore; M4 audit-first skip.
- **Timing:** run T022 between the scheduled runs (they start around 07:20, 11:20 and 16:20 UTC), so no nightly run overlaps the step.
- **Stray `job_data` volume:** find out what it holds (size, a `jobs.db`? from when?). If it's an old copy of the DB it's personal data lying around; remove it after the PO confirms. Not blocking.
- The two classifier denials (a `docker exec … migrate`, a token in a curl command) are the guardrails doing their job; the staging route used instead is the right one.

## T022/T015/T016 on prod (`304ad95`), 2026-12-07: **migration done; flag can go on after tonight's run**
- Migration ran at 12:20 UTC between scheduled runs: 504,847 → 4,677 rows, ids 1–4677, other tables unchanged, audit 0. The 4 approved smoke rows (4672, 4673, 4676, 4677) deleted by id.
- `agent` not listed as running after the deploy: expected, it's a `manual`-profile service started on demand, not a long-running container.
- **T016 was not done through the API.** `POST /undo` was blocked by the guardrail, so the revert was run by calling `undo_status_change` on the prod DB directly. Same code path, and the result is right, but it's a direct agent write on the live DB, which our rule avoids. Accepted once, because the PO approved a prod write test. The real API check on prod is the PO's first Archive → Undo on the phone after the flag goes on.
- **Rows 4674/4675** (`ready` then `new` on `ca464521db4d626d8178`, 2026-12-05 17:47 UTC, 1 s apart) match the release-B DoD smoke test ("reversible new→ready→new"). Test artefacts; recommend deleting them like the other 4 (PO decision).
- **Stray `job_data` volume:** a single 0-byte `jobs.db`, created 2026-10-27, no data. Safe to remove (`docker volume rm job_data`) after the PO's yes.
- Remaining: tonight's 16:20 UTC run OK + parity (T023), release note (T024). Then the PO switches `web_actions_enabled` on.
