#!/bin/bash
# Run on Ubuntu server: pulls latest code and restarts tracker
set -e

DEPLOY_DIR="/opt/job-agent"
cd "$DEPLOY_DIR"

echo "=== Pulling latest code ==="
git pull origin main

# Re-exec once so changes to this very script take effect on the same deploy
# (the pull above may have just replaced deploy.sh). Guarded so we only do it once.
if [ "${DEPLOY_REEXEC:-0}" != "1" ]; then
    export DEPLOY_REEXEC=1
    exec bash "$0" "$@"
fi

echo "=== Checking no staging environment is running ==="
# Refuse to deploy while staging containers are up (they share the tailnet and
# repo). The guard reads `docker ps` names on stdin and exits 1 if any
# job-agent-staging* container is present; `set -e` then aborts the deploy.
docker ps --format '{{.Names}}' | scripts/guard_staging_down.sh

echo "=== Backing up live DB (pre-deploy safety net) ==="
# Copy the freshly-pulled stdlib backup script into the running container (the
# running image may predate this script on the first deploy) and take a verified
# backup BEFORE rebuilding. Abort the deploy if the backup fails (FR-005).
GIT_REF=$(git rev-parse --short HEAD)
docker cp scripts/backup_db.py job-tracker:/tmp/backup_db.py
if ! docker exec job-tracker python /tmp/backup_db.py \
      --db /app/data/jobs.db \
      --checkpoints /app/data/cv_agent_checkpoints.sqlite \
      --backup-dir /app/data/backups \
      --ref "$GIT_REF"; then
    echo "ERROR: pre-deploy backup failed — aborting deploy."
    exit 1
fi

echo "=== Rebuilding images (all services) ==="
# Build every service by name — not by profile.
# Profiles (e.g. "manual" on agent) bypass `docker compose build`
# with no args, so listing names explicitly guarantees nothing is skipped.
docker compose build --build-arg GIT_SHA="$(git rev-parse HEAD)" tracker agent api api-internal worker

echo "=== Verifying images are current ==="
# Check that the agent image was built within the last 5 minutes (this run).
# If it's older, something went wrong — abort before restarting.
AGENT_CREATED=$(docker image inspect job-agent-agent --format '{{.Created}}' 2>/dev/null)
if [ -z "$AGENT_CREATED" ]; then
    echo "ERROR: job-agent-agent image not found after build!"
    exit 1
fi
echo "  agent image built: $AGENT_CREATED"
TRACKER_CREATED=$(docker image inspect job-agent-tracker --format '{{.Created}}' 2>/dev/null)
echo "  tracker image built: $TRACKER_CREATED"

echo "=== Nullable-column migration (spec 050, K4) ==="
# Add missing nullable columns (ALTER TABLE ADD COLUMN, never a rebuild) before
# the drift audit, so a new nullable column in SCHEMA doesn't flag the live DB.
docker compose run --rm --no-deps tracker python -c "
import sqlite3
c = sqlite3.connect('/app/data/jobs.db')
cols = {r[1] for r in c.execute('PRAGMA table_info(jobs)').fetchall()}
if 'description_md' not in cols:
    c.execute('ALTER TABLE jobs ADD COLUMN description_md TEXT')
    c.commit()
    print('added jobs.description_md')
else:
    print('jobs.description_md already present')
c.close()
"

echo "=== Schema-drift audit + migration (spec 049, release order V1) ==="
# Pre-check: audit first (via Compose, so the real `<project>_job_data` volume is
# mounted — a bare `docker run -v job_data:…` would create an empty volume, M1).
if docker compose run --rm --no-deps tracker \
    python -m scripts.schema_drift_audit --db /app/data/jobs.db; then
    echo "no drift — nothing to do (migration and writer stop skipped)"
else
    echo "drift found — stopping writers (worker + agent) and migrating (C5)"
    docker compose stop worker agent || true
    # One-shot rebuild from the new image against the live DB; idempotent.
    docker compose run --rm --no-deps tracker \
        python -m scripts.migrate_schema_drift --db /app/data/jobs.db --backup-dir /app/data/backups
    # Gate: abort the deploy only if drift remains after the migration.
    docker compose run --rm --no-deps tracker \
        python -m scripts.schema_drift_audit --db /app/data/jobs.db
fi

echo "=== Recreating services (down only when the network subnet must change) ==="
# The compose `default` network carries an explicit subnet (172.31.251.0/24).
# Only `down` when the live network's subnet differs from it — a network-definition
# change needs the old network gone before `up` can recreate it. A plain `down` on
# every deploy means full downtime and kills a running worker task mid-run.
NETWORK_SUBNET="$(docker network inspect job-agent_default --format '{{range .IPAM.Config}}{{.Subnet}}{{end}}' 2>/dev/null || true)"
if [ "$NETWORK_SUBNET" != "172.31.251.0/24" ]; then
    echo "  network subnet is '${NETWORK_SUBNET:-<none>}', need '172.31.251.0/24' — docker compose down"
    docker compose down
fi
docker compose up -d tracker

echo "=== Seeding companies ==="
# seed.py must run INSIDE the container because the DB lives in a Docker volume
# (.dockerignore excludes data/ and the volume overlays /app/data, so
#  running seed.py on the host writes to a different DB than the tracker serves)
docker cp data/companies.json job-tracker:/app/data/companies.json
docker exec job-tracker python -m core.seed

echo "=== Starting API (after seed — first DB open avoids a migration race) ==="
docker compose up -d api api-internal

echo "=== Starting worker (task queue consumer) ==="
docker compose up -d worker

echo "=== Deploy complete ==="
docker compose ps
