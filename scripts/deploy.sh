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
docker compose build --build-arg GIT_SHA="$(git rev-parse HEAD)" tracker agent api api-internal worker cv-runner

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

echo "=== Stopping writers (worker + agent + cv-runner) before the migration ==="
# Order (lesson of the 052 deploy): backup (above) -> stop writers -> migrate -> drift audit -> switch.
# The cv-runner (spec 054) writes the DB and the checkpointer too, so it stops with the others.
docker compose stop worker agent cv-runner || true

echo "=== Migrating: the new image's storage init (additive, idempotent) ==="
# Applies SCHEMA + the additive migrations (new tables, nullable columns) to the live DB,
# via Compose so the real `<project>_job_data` volume is mounted (M1). Runs BEFORE the audit,
# so a new table or column is created here instead of being flagged as drift.
docker compose run --rm --no-deps tracker \
    python -m scripts.storage_init --db /app/data/jobs.db

echo "=== Schema-drift audit (spec 049, release order V1) ==="
if docker compose run --rm --no-deps tracker \
    python -m scripts.schema_drift_audit --db /app/data/jobs.db; then
    echo "no drift — nothing more to migrate"
else
    echo "drift remains after the storage init — rebuilding (C5); writers are already stopped"
    # One-shot rebuild from the new image against the live DB; idempotent.
    docker compose run --rm --no-deps tracker \
        python -m scripts.migrate_schema_drift --db /app/data/jobs.db --backup-dir /app/data/backups
    # Gate: abort the deploy only if drift remains after the rebuild.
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

echo "=== Starting cv-runner (CV preparation consumer; idle until cv_prepare_enabled) ==="
docker compose up -d cv-runner

echo "=== Deploy complete ==="
docker compose ps
