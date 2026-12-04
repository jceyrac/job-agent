---
feature: 046-web-foundation
agent: cto
stage: plan
verdict: changes-requested
confidence: high
skills_used: [team-protocol, speckit-plan (structure), speckit-analyze (spec ↔ plan consistency)]
---
## Summary
Good plan: same origin, no new runtime, Claude on the security path, FR-003 treated first. But the FR-003 mechanism as written does not hold under Docker networking, and the session layer adds a schema change, a frozen-file edit and renewal logic that R0 may not need. Two blocking items, one PO decision, five should-fix.

## Findings — blocking
1. **The two-listener split does not isolate the edge port** (`plan.md` › FR-003, `data-model.md` › Identity trust). For Docker to publish `127.0.0.1:8601` to the host, uvicorn inside the `api` container must bind the container's network interface (`0.0.0.0` or its bridge IP), not the container loopback. That same interface is reachable by `worker`, `agent` and `tracker` on the compose network, so `http://api:8601` stays reachable and forged headers are trusted there. "Container-loopback bind + host-loopback publish" cannot be combined, and "exact binding finalized in tasks" defers the one thing the spec says must be settled first. Keying trust on `scope["server"][1]` is sound only if the port itself is unreachable from peers.
   **Fix — pick one and prove it on staging:**
   - **(a) `api` on host networking** (`network_mode: host`). Uvicorn binds the edge listener to `127.0.0.1:8601` (true host loopback, which is Tailscale's recommendation) and the internal listener to the Docker bridge gateway (e.g. `172.17.0.1:8600`), with the other containers reaching it via `host.docker.internal:host-gateway`. Containers cannot reach host loopback. Only root on verva could forge headers, which is the same trust as today. **Recommended.**
   - **(b) Dedicated edge network.** `api` alone sits on a network named `edge`, which is the only one with the published port, and the edge listener binds only the `edge` interface IP. This works, but it depends on Docker internals (which IP the publish targets) and is easier to break in a later compose edit.
   - **Either way, add a topology test on staging, not just the unit test:** from inside the `worker` container, `curl -H 'Tailscale-User-Login: x' http://api:8601/v1/me` must **fail to connect**, and the same request on `:8600` must return 401. The unit test on `scope["server"]` proves the middleware logic, not the network.
2. **`core/storage.py` is frozen** (`CLAUDE.md` › NEVER modify). The plan adds a `sessions` table through `JobStorage` but the spec doesn't name the file. If sessions stay (see the PO decision below), the spec must say so explicitly and the expand-only migration needs a backup step and the month-end guard in tasks.

## Needs PO decision
**Resolved (PO, 2026-12-04): Option 1, per-request identity, no sessions in R0; host networking for `api` (finding 1a). Recorded in spec.md › Clarifications.**

**Do we need server-side sessions at all in R0?** Behind `tailscale serve`, **every** request on the edge listener already carries an authentic `Tailscale-User-Login`. The API can map it to a `user_id` on each request, so no cookie, no `sessions` table, no renewal logic and no schema change are needed. Removing a device from the tailnet then cuts access **immediately**, not within 12 h.
- Option 1: **per-request identity, no sessions (recommended).** Smaller, nothing in storage, nothing frozen touched, nothing to deploy at month end. CSRF still applies, because a malicious page open in your browser could send requests to the verva origin and Serve would add the headers, so keep the Origin check on state-changing requests (FR-006). FR-005 changes to "no API secret in the browser; no session store in R0". Sessions arrive later with the public-exposure login (`docs/api-exposure.md`), where they're needed anyway.
- Option 2: keep the plan's `sessions` table (12 h, sliding). Note that the plan's renewal, which bumps `expires_at` on every valid request without re-checking the allowed list, makes an active session last indefinitely. Renewal should re-read the identity header and the allowed list.

## Findings — should-fix
3. **Static and API routing on one port.** Today Serve maps `/api` → `127.0.0.1:8601` and strips the prefix. The front at `/` needs a second Serve mapping to the same edge port, and the app must route static paths without catching `/v1/*`, `/docs` or `/openapi.json`. SPA deep links (`/jobs/123`) fall back to `index.html` only for non-API paths. Add a test for both.
4. **FR-013 flag is undefined.** Name it: either a `config` key read at request time (`web_front_enabled`, Principle XI), or removing the `/` Serve mapping, which is an ops step and not a flag. Recommend the `config` key, because it rolls back in seconds and is testable.
5. **New dependencies need justification** (Constitution › Dépendances): react, react-dom, a router, vite, typescript, vitest, an OpenAPI type generator (e.g. `openapi-typescript`), lucide-react, plus self-hosted Inter files. List them with versions at least 14 days old, as for FastAPI.
6. **Build pipeline.** The `api` image gains a Node build stage (multi-stage Dockerfile, Node absent at runtime). Say so, and make CI build `web/` before the image so a broken front fails CI, not the deploy.
7. **FR-012 is missing from the structure.** Add the constitution PATCH (record the `web/` stack) and the `CLAUDE.md` edit scoping "Streamlit-native" to `tracker/`, plus moving the three internal clients to `:8600` (`docker-compose.yml`, `JOB_AGENT_API_URL`), as explicit tasks.

## Nice-to-have
- Scope names are confirmed as `read:me`, `write:me`, `tasks:run` (`api/routers/*`). Good.
- **Estimate:** R0 at 5–7 days (identity 1.5, shell and tokens 1.5, Feed and job view 2, CI/build/deploy 1–1.5). Unknown: whether host networking works cleanly with the current `job_data` volume and the worker's DB access.

## Hand-offs
- **evals:** gate after `/speckit-tasks` + `/speckit-analyze`. Check the staging topology test (finding 1) as a hard criterion.
- **ux-lead:** none for the plan. The R0 mockups are approved.

## Skill proposals
none

---
## Post-implementation review: release A (T001–T009), commit `cf46a2d`, 2026-12-04
verdict: **changes-requested** · reviewer: cto (Claude chat; replaces Claude authorship, per PO)

### Blocking (fix before T010/staging)
- **R1 — The internal listener binds every host interface.** With `network_mode: host`, `uvicorn … --host 0.0.0.0 --port 8600` (`docker-compose.yml`, api `command`) listens on verva's LAN interface and on `tailscale0`, in plain HTTP. Today the API is reachable only on `127.0.0.1` plus Serve's TLS. This exposes the bearer-token API in clear text on the LAN: a Principle VII regression, even though identity headers are stripped there. Bind the Docker host gateway only (`${DOCKER_GATEWAY_IP:-172.17.0.1}`, the address `host-gateway` resolves to), and add a startup guard that refuses `0.0.0.0`/`::` for the internal listener.
- **R2 — Trust is default-allow.** `api/identity.py`: `IdentityTrustMiddleware` strips headers only when the port is in `_INTERNAL_PORTS`, and `_EDGE_PORTS` is never used. Any port not listed is therefore **trusted**, including staging's internal `:8610` unless someone remembers `TAILSCALE_INTERNAL_PORTS`, and any future listener. Invert it: **strip unless the port is in `_EDGE_PORTS`**. Drop `TAILSCALE_INTERNAL_PORTS`.
- **R3 — The FR-003 regression test doesn't exercise the real path.** `tests/test_identity.py:69` tests the helper `strip_identity_headers()`, but the middleware re-implements the filter inline rather than calling the helper. A bug in the middleware would pass the test. Add an app-level test that sends an ASGI request with `scope["server"] = ("172.17.0.1", 8600)` and a forged header to `/v1/me`, expecting 401, plus the same request on an **unlisted** port (expect 401, which proves R2). Make the middleware call the helper.

### Should-fix (before release B, can ride with the above)
- **R4 — Origin check versus Serve's Host header.** `_same_origin` compares `Origin` with `Host`. If `tailscale serve` forwards a rewritten `Host` (backend address), every legitimate same-origin POST from the front gets a 403. Read-only R0 won't notice; R1 will. Compare instead against an explicit `WEB_ALLOWED_ORIGINS` (prod `https://verva.taild1340b.ts.net:8443`, staging `:10000`). Check during staging what Host Serve actually forwards, and record it in T024 docs.
- **R5 — Use pure ASGI middleware rather than `BaseHTTPMiddleware`.** The tasks router streams SSE (`api/routers/tasks.py:64`, `StreamingResponse`). `BaseHTTPMiddleware` wraps responses and is the documented source of streaming and cancellation issues in Starlette (1.8.0 here). Both new middlewares are a few lines as plain ASGI (`scope`/`receive`/`send`). Add an SSE smoke test through the middlewares.
- **R6 — Process supervision.** `sh -c "uvicorn … & uvicorn … & wait"`: if one uvicorn dies, the container stays "up" with half an API, and `sh` doesn't forward SIGTERM (10 s kill on every deploy). Run two compose services from the same image instead (`api` = edge 127.0.0.1:8601, `api-internal` = gateway:8600, both `network_mode: host`, `restart: unless-stopped`). SQLite WAL with `BEGIN IMMEDIATE` already handles several processes (worker today).

### Good
- Bearer wins over identity, keeping its own scopes (`api/deps.py`). Identity path gets exactly `IDENTITY_SCOPES`. Case-insensitive stripping of all duplicates. Allowed list empty or invalid refuses everyone. 841 tests green.

### Gate
Fix R1–R3 (and R4–R6 if done together), then T010 + staging topology test. The topology test should also check, from another LAN machine or the Mac off-tailnet, that `verva:8600` refuses connections (R1).

### Re-review — commit `36d9cc6`, 2026-12-04: **approve, with two small fixes to land first in T010**
- R1 ✅ `api-internal` binds `${DOCKER_GATEWAY_IP:-172.17.0.1}:8600`, and its start command refuses `0.0.0.0`/`::`.
- R2 ✅ `strip_identity_headers` is default-deny: only `_EDGE_PORTS` trust the headers.
- R3 ~ The middleware now delegates to the helper, and the tests go through ASGI with `scope["server"]` ports 8600/8601/9999. **But they use a test-only app** (`tests/test_identity.py` `_app()` adds the middlewares itself). The real wiring in `api/main.py:84-85` is untested: deleting those lines would keep every test green. **F1:** add one test on `create_app()` (reuse the existing API test DB fixture) where a forged `Tailscale-User-Login` on port 8600 to `/v1/me` returns 401, and the edge port with an allowed login returns 200.
- R4 ✅ The Origin allow-list replaces the Host comparison. **F2 (bug):** `OriginCheckMiddleware` tests `startswith("bearer ")` on the raw header, but clients send `Bearer …`, so the bearer exemption never applies. Lower-case the value first and add a test (cross-origin POST with `Authorization: Bearer …` is not rejected by the Origin check).
- R5 ✅ Both are pure ASGI, with an SSE test through them.
- R6 ✅ Two services, `api` and `api-internal`, exec'd uvicorn, so SIGTERM reaches it.

**Watch at T010/T011 (staging):**
- Staging's edge listener is `:8602`, so the staging `api` must set `TAILSCALE_EDGE_PORTS=8602` (otherwise identity is stripped: safe, but the app won't sign in), and `WEB_ALLOWED_ORIGINS` must include `https://verva.taild1340b.ts.net:10000`.
- If verva runs a host firewall (ufw), traffic from containers to `172.17.0.1:8600` may be dropped. Allow only the Docker subnets to that address and port, and document it in T024.
- Topology test: from `worker`, `host.docker.internal:8601` refuses the connection and `:8600` returns 401. From the Mac on the LAN, `verva:8600` and `verva:8601` both refuse.

### Staging topology test (T011), 2026-12-04: **blocked by the host firewall (expected risk), design holds**
- 3 of 4 probes as expected. Worker → internal `:8610` fails although `ss -ltn` shows `172.17.0.1:8610 LISTEN`, which points to the host firewall (ufw, default deny incoming) dropping container → host traffic.
- **Caveat on the passing probe:** worker → edge `:8602` *timed out* rather than being *refused*. A timeout means the packet was dropped by the firewall, so that probe currently proves nothing about the loopback bind. The proof of the bind is `ss -ltn` showing `127.0.0.1:8602` only. Keep that output as evidence.
- **Recommended fix (PO applies on verva; it needs his sudo):**
  1. **Pin the subnets** so the rules survive `docker compose down/up` and staging re-creation: in prod compose, `networks.default.ipam.config[0].subnet: 172.31.251.0/24`; in staging, `docker network create --subnet 172.31.250.0/24 "$NETWORK"`. Today both get a random subnet, and staging's changes on every `up`.
  2. **Two narrow firewall rules, no interface match.** Compose-network containers enter through `br-<id>`, not `docker0`, so `in on docker0` would not match. Allow tcp from `172.31.251.0/24` to `172.17.0.1` port `8600` (prod), and from `172.31.250.0/24` to `172.17.0.1` port `8610` (staging). Exact commands are in the chat of 2026-12-04.
  3. Document both in `docs/infrastructure.md` (T024), and make `scripts/staging.sh up` fail with a clear message when `:8610` is unreachable from the staging network.
- Alternative considered: a Unix socket shared through a volume (no TCP, no firewall). Cleaner, but every API client (tracker, worker, agent, the `core/` HTTP client) needs a transport change. Not worth it for R0.

### Exposure probes from the Mac, staging `31814d1`, 2026-12-04 22:10: **PASS**
- `ss -ltn` on verva: `127.0.0.1:8601`, `127.0.0.1:8602`, `172.17.0.1:8610`. Nothing on `0.0.0.0`, the LAN or the Tailscale address.
- LAN `192.168.1.35` on 8600/8601/8610: refused; 8602: timed out, no HTTP. Tailscale `100.74.139.28` on all four: refused. No HTTP answer anywhere.
- Public `77.196.233.23` (a second address on `eno1`) on all four: TCP accepted in ~9 ms but no HTTP answer within 5 s. Nothing listens on that address for these ports (see `ss`), so the handshake comes from the router/NAT path, not job_agent. Not a job_agent finding; it feeds the separate firewall review.
- Front door `https://verva.taild1340b.ts.net:10000/api/health`: 200. `/api/v1/me` from the Mac: 401 "This device isn't allowed". The identity headers reach the edge listener; only the allowed list (`jceyrac@github`) is still unset on staging.

### Identity allow-list live, staging `31814d1`, 2026-12-04: **PASS**
- Set `TAILSCALE_ALLOWED_USERS={"jceyrac@github":"d3095043acd547b58c4195b4207a85fd"}` on the staging `api` + `api-internal` containers (edge uses it; internal strips the headers so it never consults it). `d3095043…` is the human `users.id` (the only non-`platform` row).
- `/api/v1/me` from the Mac → **200**, `id=d3095043…` "Jean Claude".
- T011 probes (worker): internal `:8610` → **401** (forged header stripped); edge `:8602` → **unreachable** (loopback-only, `ss -ltn` shows `127.0.0.1:8602` + `172.17.0.1:8610`).
- `TAILSCALE_ALLOWED_USERS` documented in `.env.example` + `docs/infrastructure.md` so release A can't ship empty.
