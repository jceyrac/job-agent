# Infrastructure — network exposure (spec 033, FR-013)

The production tracker has **no authentication**, so it is reachable **only over
the Tailscale network**, never from the LAN or any other interface. The compose
publish binds to loopback; `tailscale serve` forwards the tailnet port to that
loopback port.

## Port map (verva)

| Port | Owner | Type | Notes |
|---|---|---|---|
| 443 | **nginx (Nextcloud)** | HTTPS | `tailscale serve` must **never** use it |
| 8501 | tracker (prod) | TCP | `tailscale serve --tcp=8501` |
| 8443 | API (prod) | HTTPS under `/api` | `tailscale serve --https=8443 --set-path /api` |
| 8502 | tracker (staging) | TCP | `scripts/staging.sh` |
| 10000 | API (staging) | HTTPS under `/api` | `scripts/staging.sh` |

## How it works

- `docker-compose.yml` publishes the tracker loopback-only:
  `"127.0.0.1:8501:8501"` — the port is unreachable from outside the host.
- `tailscale serve` (a persistent tailscaled setting) forwards tailnet TCP 8501
  to `127.0.0.1:8501`. It survives a reboot of verva with no manual step.

## Docker subnets and firewall (spec 046)

The API runs two host-network listeners (FR-003): the **edge** listener on
`127.0.0.1:8601` (Tailscale only) and the **internal** listener on docker0's
gateway (`172.17.0.1`), which is what `host.docker.internal` resolves to inside
the other containers.

The compose/staging bridge subnets are pinned so the containers' **source** IPs
are stable — the `from` side of the firewall rule. The internal listener's
**destination** is always docker0's gateway:

| Network | Containers live on (source) | Internal listener (destination) |
|---|---|---|
| prod compose (`default`) | `172.31.251.0/24` | `172.17.0.1:8600` |
| staging (`job-agent-staging`) | `172.31.250.0/24` | `172.17.0.1:8610` |

The host firewall (ufw) must allow the containers to reach the internal listener
on docker0's gateway — and **only** that. The edge listener stays loopback-only,
never firewalled open.

```bash
# prod: compose containers → internal API listener (docker0 gateway)
ufw allow from 172.31.251.0/24 to 172.17.0.1 port 8600 proto tcp
# staging: staging containers → staging internal API listener
ufw allow from 172.31.250.0/24 to 172.17.0.1 port 8610 proto tcp
```

`scripts/staging.sh up` verifies the staging internal listener is reachable from
the staging network and fails loudly if a firewall rule is missing.

## Identity allow-list (spec 046, FR-004)

The web front signs in from the device's Tailscale identity on every request — no
password, token or session. `tailscale serve` adds `Tailscale-User-Login` /
`Tailscale-User-Name` to the requests it proxies and strips any client-sent copy, so
those headers are authentic only on the edge listener (the internal listener strips
them before auth and never consults the allow-list).

`TAILSCALE_ALLOWED_USERS` maps `Tailscale-User-Login` → `users.id` as a JSON object.
It is **default-deny**: empty or missing means everyone is refused. Set it in `.env`
(see `.env.example`) so both listeners carry it.

```bash
# get the user id from the live DB:
sqlite3 data/jobs.db "SELECT id FROM users WHERE display_name='Jean Claude'"
# then in .env:
TAILSCALE_ALLOWED_USERS={"jceyrac@github":"<user_id>"}
```

The user id is server configuration, never shipped in the `web/` bundle.

## Front serving at `/` (spec 046, FR-001)

The built `web/` front is served on the **same tailnet origin** as the API, at the
root path `/`, next to `/api`. `tailscale serve` proxies both paths to the same
edge listener (`127.0.0.1:8601` prod, `127.0.0.1:8602` staging); it matches the
longest path first, so `/api/*` strips the prefix and reaches the API while `/*`
reaches the front (SPA fallback to `index.html`).

```bash
# prod (8443)
tailscale serve --bg --https=8443 --set-path /api http://127.0.0.1:8601
tailscale serve --bg --https=8443 --set-path /    http://127.0.0.1:8601
# staging (10000) — scripts/staging.sh does this
tailscale serve --bg --https=10000 --set-path /api http://127.0.0.1:8602
tailscale serve --bg --https=10000 --set-path /    http://127.0.0.1:8602
```

The front is gated by the `web_front_enabled` config key (off → `/` serves
nothing, `/api` and Streamlit unaffected). There is **no service worker** — the
PWA installs to the home screen (manifest + icon) but caches nothing offline.

## Prerequisite (run once on verva)

`tailscale serve` is a privileged operation. On a fresh install it needs root, so
grant your user the operator role once:

```bash
sudo tailscale set --operator=$(whoami)
```

After this, the non-root `tailscale serve` calls below run without `sudo`. (The
alternative — prefixing each `tailscale serve` with `sudo` — needs a password on
every call and is not suitable for `scripts/staging.sh`.)

## Enable (run once on verva)

```bash
tailscale serve --bg --tcp=8501 tcp://127.0.0.1:8501
```

## Verify

```bash
tailscale serve status
# expect a TCP forward for 8501 → tcp://127.0.0.1:8501
```

From a tailnet device, `http://100.74.139.28:8501` (and `/job_detail?id=<id>`)
load; from a non-tailnet LAN device, `http://<verva LAN IP>:8501` is refused.

## Undo

```bash
tailscale serve --bg --tcp=8501 off
```

## Deploy order (FR-013)

To avoid tailnet downtime, apply the switch in this exact order:

1. Deploy the compose change (`"127.0.0.1:8501:8501"`).
2. **Immediately** run `tailscale serve --bg --tcp=8501 tcp://127.0.0.1:8501`.
3. Verify with `tailscale serve status` (and the tailnet URL).

The in-container health check (`localhost:8501`) keeps working unchanged
throughout.

---

# API exposure — tailnet HTTPS under `/api` (spec 041, FR-016)

The read-only API (`api/` service) listens on `127.0.0.1:8601` only, and is
served over the tailnet with **TLS under a path** (not a raw TCP forward like
the tracker). Tailscale terminates TLS and proxies
`https://<verva>.<tailnet>.ts.net:8443/api/…` → `http://127.0.0.1:8601/…`, stripping
the `/api` prefix before forwarding. The app sets `root_path="/api"` so generated
URLs (OpenAPI, `/docs`) carry the prefix.

> **Decision amendment (2026-10-24).** The original spec-041 decision used
> `--https=443`. Port 443 belongs to **nginx** on verva (Nextcloud), so the API
> moved to **8443** and staging to **10000** — `tailscale serve` must never use
> 443 (see the port map above).

## Prerequisite (one-time, Tailscale admin console)

`--https` needs **MagicDNS** and **HTTPS certificates** enabled for the tailnet.
Without them `tailscale serve --https` refuses to start (no certificate). MagicDNS
also supplies the stable `https://<verva>.<tailnet>.ts.net` name. (The `sudo
tailscale set --operator=$(whoami)` step above still applies.)

## Enable (run once on verva)

```bash
tailscale serve --bg --https=8443 --set-path /api http://127.0.0.1:8601
```

The tracker keeps its existing `tcp 8501` exposure unchanged.

## Verify

```bash
tailscale serve status
# expect an HTTPS forward for /api → http://127.0.0.1:8601 on 8443
```

From a tailnet device, `https://<verva>.<tailnet>.ts.net:8443/api/health` returns
`200 {"status":"ok","version":"<sha>"}` with a valid certificate (no `-k`).
From a non-tailnet LAN device, `http://<verva LAN IP>:8601` is refused (the
compose publish is loopback-only).

## Configuration

Clients and scripts read the API base URL from `JOB_AGENT_API_URL` (the cv_agent
defaults to the prod URL — FR-016):

- from the tailnet: `https://<verva>.<tailnet>.ts.net:8443/api`
- on the host: `http://127.0.0.1:8601` (the compose publish is loopback-only)
- in-container: `http://api:8601` (the compose service name — the host's
  `127.0.0.1` is **not** the `api` container's loopback)

`scripts/health_check.py --api-url` defaults to `$JOB_AGENT_API_URL`, falling back
to `http://127.0.0.1:8601` for a host-side run. The `tracker` service sets
`JOB_AGENT_API_URL=http://api:8601` in compose, so the post-deploy check (run via
`docker exec job-tracker …`) reaches the API by service name without an explicit
`--api-url`.

## Forwarded headers

Only the loopback proxy (tailscaled on the same host) may set forwarded headers.
The `api` container binds `127.0.0.1:8601`, so the app does **not** enable
`--forwarded-allow-ips=*`.

## Undo

```bash
tailscale serve --bg --https=8443 off
```

---

# Ingestion via API — platform identity (spec 045)

When `ingest_via_api=on`, the `agent` cron run and the `worker`'s scrape tasks
stop writing the catalogue directly and instead POST the collected postings to
`POST /v1/ingest/batch` as the **platform principal** — a non-human `users` row
(`is_service=1`) that owns ingest-only tokens.

- **Token**: created once on the host:
  `python -m scripts.api_token create --name platform-ingest --user platform --scopes ingest`
  (the raw token is printed once, then only its SHA-256 hash is stored). It is
  provided to the `agent` and `worker` containers via `JOB_AGENT_API_TOKEN` in the
  compose `.env` — **never committed** (`.env` is gitignored; `.env.example`
  carries a placeholder only).
- **In-network base**: both containers reach the API at `http://api:8601` (the
  compose service name, not the host's `127.0.0.1`). This is `_IngestClient`'s
  default; `JOB_AGENT_API_URL=http://api:8601` is set on `agent`/`worker` (and
  `tracker`) to make it explicit.
- **Flag**: the `config.ingest_via_api` key is the **single source of truth**
  (default `off`; flip it in the DB with no redeploy — `off` keeps the direct
  path unchanged and is the rollback at every step). `INGEST_VIA_API` (env) is a
  **staging/test bootstrap only**: it is consulted solely when the config key is
  absent, and its use is logged loudly to stderr; an env override set alongside a
  configured key is ignored (and logged). It must not appear in verva's `.env`.

---

# Worker — task queue consumer (spec 043)

The `worker` container runs `python -m core.worker` and consumes the `tasks`
table. It is **not a network service** — it has no published port and nothing in
`tailscale serve` references it — so it is reachable only from the host and the
other containers on the compose network, never over the tailnet.

- Shares the `job_data` volume (reads/writes `jobs.db` directly) and is serialized
  with the cron pipeline (`core.main`) through a shared `flock` (`pipeline_lock`),
  so the worker and cron never run at once.
- `restart: unless-stopped`, json-file log rotation (same as `agent`).
- Writes `config["worker.heartbeat"]` every ~15 s; `scripts/health_check.py`
  reports its age and gates on a stale threshold (spec 043, FR-005).

---

# LinkedIn pacing (spec 057, supersedes 051's pacing, refusal handling and cooldown)

LinkedIn runs once a day (first pipeline run of the UTC day) as a static list of 29 calls: 4 terms x 6
countries, "chef de produit" in France, and a second page (offset 10) for Switzerland only. One call asks
for one page of 10 results. All knobs live in `core/scrapers/boards/linkedin.py`; changing one is a
one-line edit plus the matching test update.

| Knob | Value | Meaning |
|---|---|---|
| `SEARCH_PAUSE` | 35-55 s | random pause before each call after the first |
| `DETAIL_PAUSE` | 15-30 s | random pause before each description fetch after the first |
| `RETRY_PAUSE` | 60-120 s | pause before each repeat of a refused request |
| `MAX_RETRIES_PER_REQUEST` | 3 | repeats after the first refusal of one request (4 refusals stop the run) |
| `MAX_REFUSALS_PER_RUN` | 8 | refused responses of the run, repeats included (the 8th stops the run) |
| `MAX_DESCRIPTIONS_PER_RUN` | 60 | unknown postings described per run, in listing order; the rest waits for the next run |
| `LINKEDIN_BUDGET_SECONDS` | 3300 | no new description fetch after 55 minutes; the rest is counted in `descriptions_capped` |

A stop (`stopped_429`) costs only that run: there is no cooldown any more, the next day's run goes ahead.
A leftover `scraper.linkedin.cooldown=pending` value is ignored and removed by the next `completed` run.
A timeout stops the run at once (no repeat). The one-line run summary on the source's `last_outcome` config
value carries `requests`, `refusals`, `retries`, `pause_seconds` and `descriptions_capped`.

**Pipeline time.** A run is about 45 minutes (29 x 45 s of pauses plus 60 x 22 s), up to about 72 minutes
in the worst case without the 55-minute guard, then the other sources and scoring. The nightly cron
(`flock -n`, no timeout) and the 300 s cron lock wait are unchanged. The worker's `TASK_TIMEOUTS["scrape"]`
is raised from 3600 s to 7200 s because that task runs the same broad scrape including LinkedIn. Trade-off:
a stuck manual scrape can hold the pipeline lock for up to 2 hours before it is killed; the once-a-day gate
means a manual scrape after the nightly run skips LinkedIn, so the long case is rare.

**Staging probe.** `python -m scripts.linkedin_probe --staging` (run with `docker compose exec` in the staging
container only, and only with the PO's explicit go) makes one bounded scrape (3 searches, 5 descriptions) with
real requests, prints counts and a per-request table (kind, HTTP status, retry number, pause before it) and
writes nothing. Nothing in `docker-compose.yml`, `scripts/staging.sh` or `scripts/deploy.sh` sets it.

