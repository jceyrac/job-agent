# Master CV behind the API (spec 052) — runbook

The master CV is the factual source the CV agent builds every CV from. It moves from a hand-edited file on the Mac (`~/AI-Suite/.cv_pipeline/cv_data_master.json`) to a **versioned record in the database**, served by the API. The file stays as a read-only export for the render harness and as a fallback.

**The master is personal data.** Scripts and logs print only counts, versions, sizes, hashes and PASS/FAIL. **Never copy the master file to verva** — it is piped over ssh from the Mac, stays in memory, and is never written on the server.

## One-time import (run by the PO, from the Mac) — cto S1

The import is a write to the live database. Agents never run it on prod; Claude Code rehearses it on staging only.

1. **Backup first.** The script refuses unless a database backup younger than 1 hour exists in `/app/data/backups` (the same mechanism `scripts/deploy.sh` uses):

   ```bash
   ssh verva 'cd /opt/job-agent && docker cp scripts/backup_db.py job-tracker:/tmp/backup_db.py && docker exec job-tracker python /tmp/backup_db.py --db /app/data/jobs.db --checkpoints /app/data/cv_agent_checkpoints.sqlite --backup-dir /app/data/backups --ref pre-master-import'
   ```

2. **Import.** Pipe the file over ssh into the api container (no `set -x`, nothing is echoed):

   ```bash
   ssh verva 'cd /opt/job-agent && docker compose exec -T api python -m scripts.master_cv import -' < ~/AI-Suite/.cv_pipeline/cv_data_master.json
   ```

3. **Read the output.** Expected: `backup ok`, an `import report` line where every rule is `=0` (a non-zero rule means a save would be refused for that rule until the master is fixed), the section counts (6 roles, 3 optional roles, 7 competencies, 5 optional-bullet keys for today's master), two equal `sha256` lines, and `PASS: stored version 1`. On `FAIL` or `REFUSED` nothing was stored.

4. **Check later, read-only:**

   ```bash
   ssh verva 'cd /opt/job-agent && docker compose exec -T api python -m scripts.master_cv show'
   ssh verva 'cd /opt/job-agent && docker compose exec -T api python -m scripts.master_cv export --sha256'
   ```

   The `export_sha256` equals the SHA-256 of the canonical dump of the original file.

The import refuses a second run (`REFUSED: ... already has a master CV version`): a user has exactly one version 1.

## Staging rehearsal (Claude Code)

Build staging from the latest prod backup (`scripts/staging.sh up <full-sha>`), switch LinkedIn off before any probe, then take a backup inside staging and import from the Mac the same way (the file is still never copied to verva). `staging.sh run` does not forward stdin, so use the staging api container directly:

```bash
ssh verva 'docker exec job-agent-staging-api python scripts/backup_db.py --db /app/data/jobs.db --backup-dir /app/data/backups --ref rehearsal'
ssh verva 'docker exec -i job-agent-staging-api python -m scripts.master_cv import -' < ~/AI-Suite/.cv_pipeline/cv_data_master.json
```

## Reading and the switch (agent side — available from the agent step, T019)

- `CV_MASTER_SOURCE=file` (default): the agent reads `cv_data_master.json` exactly as before.
- `CV_MASTER_SOURCE=api`: the agent fetches the current version once per run, pins it for the whole run (and for `--resume`), regenerates the legacy-shape file atomically, and records the version on the application.
- **Sidecar** `cv_data_master.json.version` records the version and hash of the last export. In `api` mode a file whose hash differs from the sidecar (a hand edit) **stops the run** with a clear error. With no sidecar yet, the agent compares the file's hash with the API's `export_sha256`: equal → writes the sidecar and continues; different → stops ("the file changed since the migration").
- **Rollback**: unset `CV_MASTER_SOURCE` (or set it to `file`). Nothing to redeploy; the read routes are harmless.

## Editing

Edits are made in the app (More › Master CV) behind `web_actions_enabled`. Every save is a new immutable version with date, source (App / CLI / Migration) and a one-line summary; a save based on an older version is refused (409) and nothing is overwritten. Em dashes (—), a spaced hyphen or en dash between words in the profile, competencies and bullets, more than 10 competencies, empty required fields and a date outside `[Mon ]YYYY – [Mon ]YYYY` / `[Mon ]YYYY – Present` are refused on save, in plain words. The History screen lists versions (date, source, summary); restoring an older version is out of scope for now (shown as "later"). Lists are reordered with up/down buttons.
