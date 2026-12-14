# Quickstart: validating spec 052

Run guide only; implementation details are in `tasks.md` (not yet written). Contracts: `contracts/master-cv-api.md`. Data: `data-model.md`.

## Prerequisites

- Worktree on branch `052-master-cv-api`; `pip install -e ".[dev]"`; the real master file on the Mac at `CV_PIPELINE_DIR/cv_data_master.json`.
- Staging built **from the latest prod backup**, with `scraper.linkedin.enabled=false` set before any probe (PO note, 2026-12-14). Staging API `https://verva.taild1340b.ts.net:10000/api`, scratch outputs `CV_OUTPUT_DIR=/tmp/cv_staging_outputs`, `CV_PUBLISH=off`.

## 1. Pure core and lint alignment (local, fixture master)

- `python -m pytest tests/test_master_cv_model.py tests/test_cv_agent_lint.py -q`
- Expect: `to_legacy(from_legacy(x)) == x` on a fixture shaped like the real master; the validator refuses an em dash, a spaced dash, 11 competencies and a bad date with per-field messages and accepts `Jan 2024 – Present`; a master that passes `validate` renders a CV that passes the lint's `em_dash` and `spaced_dash` checks (`lint.py` unchanged).

## 2. Storage and concurrency (in-memory DB)

- `python -m pytest tests/test_master_cv_storage.py -q`
- Expect: version 1 import; save on `based_on=1` makes version 2; two concurrent saves on `based_on=2` produce exactly one winner and one conflict; an identical save creates no row (SC-003).

## 3. API contract, auth, isolation, no content in logs

- `python -m pytest tests/test_api_master_cv.py tests/test_api_openapi.py tests/test_api_guard.py -q`
- Expect: 403 without `write:me`; user B cannot read user A's versions; 409 and 422 write nothing; a sentinel string in a save never appears in `caplog` nor in the 422 body.

## 4. Migration and parity (FR-008, SC-001)

Claude Code rehearses on **staging only**; the **PO runs the prod import himself** (S1), after a fresh backup, with nothing echoed:

```bash
# staging rehearsal (from the Mac; the file is never copied to verva)
ssh verva 'docker exec -i job-agent-staging-api python -m scripts.master_cv import -' < ~/AI-Suite/.cv_pipeline/cv_data_master.json   # staging.sh run does not forward stdin
# prod, run by the PO from the Mac after the backup below (refuses if a version already exists)
ssh verva 'cd /opt/job-agent && docker cp scripts/backup_db.py job-tracker:/tmp/backup_db.py && docker exec job-tracker python /tmp/backup_db.py --db /app/data/jobs.db --checkpoints /app/data/cv_agent_checkpoints.sqlite --backup-dir /app/data/backups --ref pre-master-import'
ssh verva 'cd /opt/job-agent && docker compose exec -T api python -m scripts.master_cv import -' < ~/AI-Suite/.cv_pipeline/cv_data_master.json
```

- Expect the per-rule import report (all 0 for today's master), `PASS`, equal export and file SHA-256, section counts 6 roles + 3 optional, 7 competencies, 5 optional-bullet keys re-attached. Output contains no text.

## 5. Agent parity (SC-001) and edit propagation (SC-002)

```bash
export JOB_AGENT_API_URL=https://verva.taild1340b.ts.net:10000/api JOB_AGENT_API_TOKEN=<staging-token>
export CV_OUTPUT_DIR=/tmp/cv_staging_outputs CV_AGENT_CHECKPOINT_DB=/tmp/cv_staging_checkpoints.sqlite CV_PUBLISH=off
CV_MASTER_SOURCE=file python -m core.cv_agent.cli --paste --auto --title <t> --company <c> < posting.txt
CV_MASTER_SOURCE=api  python -m core.cv_agent.cli --paste --auto --title <t> --company <c> < posting.txt
```

- Expect: identical `selection` and identical rendered `cv_data_<slug>.json` for the same posting (the deterministic part; the LLM title/profile is compared by the unit parity test, which stubs the LLM). Edit one bullet in the staging app, run again with `api`: the new wording is in the selection; the earlier CV is untouched; the application row shows `master_version`.
- Hand-edit the exported file, run again with `api`: the agent stops with the drift error and writes nothing. Delete the sidecar: equal hash → sidecar rewritten and the run continues; different hash → stop (S2).

## 6. Web (after the mockups, behind `web_actions_enabled`)

- `cd web && npm run generate:api && npm run lint && npm run typecheck && npm test`; open More > Master CV on a phone viewport, light and dark; edit a bullet in under a minute (SC-004); trigger a save conflict from a second tab; run the accessibility audit (SC-005).

## 7. Release gates (every step)

`ruff check .`, `python -m pytest tests/`, CI green on the exact SHA (`tests` and `web`), staging on that SHA, ff-only merge, backup, deploy, SHA check, `tailscale serve status` lists `tcp 8501` and `https 8443 /api`, nightly run OK, tracker smoke, parity script, FELFEL/Lausanne green (SC-006).
