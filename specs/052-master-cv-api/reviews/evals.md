# evals — 052 gate (`5970915`), 2026-12-14: **PASS with two additions (A1, A2) to apply before `/speckit-implement`; no re-gate**

Checked: FR-001–FR-011 and SC-001–SC-006 against `tasks.md`; cto conditions S1–S7 and the PO answers (B1, OP5, OP6); stops; the 051 lessons.

- Every FR and SC maps to at least one task (coverage table verified against the task bodies, not just the table).
- Tests first throughout; the RED/GREEN pairs are explicit.
- PO answers are enforced, not just written: `lint.py`/`select.py` pinned byte-identical (T008, T031), and T004 cross-checks save validation against the lint's em dash and spaced dash rules, so the two can't drift.
- S1–S7 each have a named test or step. Master content stays out of logs, output, 422 bodies, summaries and fixtures (sentinel `SENTINEL-052`, synthetic fixture).
- Stops are in the right places: T012 (import report), T025 (UX), T032 (post-implementation evals), T034 (merge), T035 (deploy go), T036 (PO import).
- MVP (foundation + US1 + US4, switch default `file`) is shippable and reversible on its own.

## A1 — the new table and column must go through the 049 schema-drift guard

- `deploy.sh` runs the drift audit, and `core/schema_drift.py` derives the expected schema from `core.storage.SCHEMA`.
- T007 adds `master_cv_versions` and `job_applications.master_version` through `_migrate_master_cv` only. If they are not also declared in `SCHEMA`, either the audit flags them as unexpected on prod or a fresh DB and a migrated DB disagree.
- Add to T006/T007: both are declared in `SCHEMA`; a test runs the drift audit on (a) a fresh DB and (b) a pre-052 DB after migration, and both report no drift.
- Add to T035: the deploy order stays backup → stop writers → migrate → audit → switch, and the audit result is in the deploy report.

## A2 — the prod and staging import commands must pipe the file from the Mac

- The master lives only on the Mac (research R2). The command in T011/T036, `docker compose exec -T api ... < cv_data_master.json`, only works if the file is on verva, which would leave personal data on the server.
- Use the ssh form everywhere (T011 runbook, T012 rehearsal, T036, quickstart), run from the Mac:
  `ssh verva 'cd /opt/job-agent && docker compose exec -T api python -m scripts.master_cv import -' < ~/AI-Suite/.cv_pipeline/cv_data_master.json`
  (staging: the same through `scripts/staging.sh run`).
- The runbook states: never copy the file to verva.
- The backup step in the runbook names the exact command (the `--backup-dir /app/data/backups` mechanism `deploy.sh` already uses), so the script's "backup younger than 1 hour" check (T009) has a documented way to pass.

## Next

Apply A1 and A2 to `tasks.md` (and `quickstart.md`, `docs/master-cv.md` when written), commit, then `/speckit-implement` from T001; stop at T012.
