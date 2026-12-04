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
