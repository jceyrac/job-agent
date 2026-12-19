# The CV runner (spec 054)

The `cv-runner` service prepares tailored CVs for the web app. It consumes the `cv_prepare` and `cv_resume`
tasks (`python -m core.worker --types cv_prepare,cv_resume`), runs the CV agent, renders the PDF and Word file,
stores each version and waits for the owner's approval in the app. It takes no pipeline lock, so a scrape/score
cron never stalls a preparation.

## What it needs (prerequisites, checked in plain words by the API before a run starts)

- A **master CV** in the app (More > Master CV, spec 052) and a **CV identity** (contact profiles and photo,
  `docs/cv-identity.md`). Both are imported by the owner. The runner reads the master through the internal API
  (`CV_MASTER_SOURCE=api`) and never sees a master file from the host.
- The LLM key in `.env` (read only by `core/llm.py`; the driver subprocess gets an allow-listed environment).

## Flags

| Flag (`config` key) | Meaning |
|---|---|
| `web_actions_enabled` | The web front may perform actions at all. |
| `cv_prepare_enabled` | The Prepare CV action is offered (the job page falls back to the previous bar when off). |

Turn the feature off by setting `cv_prepare_enabled` to `off` (an in-flight run finishes or is stopped from the app).
The service heartbeat is `cv_worker_heartbeat`; the API reports `service: down` when it is stale and the app says so.

## Stopping and restarting

- `docker compose stop cv-runner`: queued runs wait and continue when it is back. A run that was executing is
  marked interrupted at the next start. A database lock is never fatal (30 s busy timeout, heartbeats retried);
  the container has `restart: unless-stopped`.
- A single run is stopped from the app (Stop preparation), which also returns the job to `queued`.

## Answering an app run from the CLI

```
ssh verva 'cd /opt/job-agent && docker compose exec cv-runner python -m core.cv_agent.cli --resume <thread> --approve|--reject …'
```

## Where things live

| What | Where (in the `job_data` volume) |
|---|---|
| Versions | `cv_versions/<user>/<job>/v<N>/` (PDF, DOCX, `pages/p-<n>.png`, sha256 recorded in `application_versions`) |
| Outputs and scratch | `cv_outputs/`, `cv_pipeline/` |
| Checkpointer | `cv_agent_checkpoints.sqlite` (the agent's graph state; protected like the DB) |

**Retention and backup.** Versions and their page images are kept indefinitely (small). The page cache is
rebuildable from the PDF and is excluded from backup; the checkpointer and `jobs.db` are backed up. Nextcloud
publishing (`CV_PUBLISH`) is unchanged and off on staging.

## Hardening

Read-only root, all capabilities dropped, `no-new-privileges`, 2 GB memory limit, a 512 MB tmpfs for scratch and the
LibreOffice profile, no published port, one volume. Document text, contact details and the photo never appear in
logs, task events or API errors.
