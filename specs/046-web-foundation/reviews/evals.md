---
feature: 046-web-foundation
agent: evals
stage: gate
verdict: approve
confidence: high
skills_used: [team-protocol, speckit-analyze (cross-artifact check), speckit-checklist (gate checklist)]
---
## Summary
Pre-implementation gate on `0fafaf6`. Spec, plan and tasks are close: approved mockups, resolved PO decisions, a test plan for FR-003. Verdict: **REVISE**. Four blocking items, all small edits to `tasks.md` and `plan.md`, none needing a new decision. Revision loop 1 of 2.

## Gate checklist
- [x] Spec: problem, prioritised stories, non-goals, testable acceptance criteria
- [x] Plan Constitution Check covers I–XI — **but see S1**: Complexity Tracking says "None" while the topology change cannot be rolled back by a flag (XI)
- [x] No frozen file touched (`core/storage.py` untouched since sessions were dropped; `CLAUDE.md` edit owned by FR-012)
- [~] Roadmap rules: flag ✓ (`web_front_enabled`), no schema change ✓, **definition of done not tasked** (S2)
- [ ] Test plan with regression test failing before the fix: **T012 is vacuous, and T011 is ordered after the fix** (B1, B2)
- [x] UI mockup approved by Jean Claude (`mockups/README.md`, 2026-12-03, canvas `1796325083-d339`)
- [x] Every "Needs PO decision" resolved (ux-lead, pm-twin, cto: all marked Decided/Resolved)
- [ ] `/speckit-analyze` findings addressed: **C1 (HIGH) open** (B3). I1 fixed by the orchestrator in `spec.md` › Assumptions, 2026-12-04.

## Findings — blocking
- **B1 — The staging topology test proves nothing as written** (`tasks.md` T012, `plan.md` › Topology test). From inside `worker`, `http://127.0.0.1:8601` is the worker's **own** loopback, and `http://api:8601` stops resolving once `api` leaves the compose network. Both fail to connect whatever the fix. The meaningful probe goes from `worker` to the **host**: `curl -H 'Tailscale-User-Login: x' http://host.docker.internal:8601/v1/me` must **fail to connect** (edge bound to host loopback only), and the same request to `:8600` must return **401**. Fix T012 and the plan text.
- **B2 — Test-first order** (`tasks.md` T004 → T011). The spec and quickstart require the FR-003 regression test to fail before the fix, but T011 comes after T004 implements it. Move the unit test (T011) **before** T004 in Phase 2 and mark it "must fail first".
- **B3 — FR-007 has no task** (analyze C1). Add to T007: identity-resolved requests get exactly `read:me`, `write:me`, `tasks:run`; plus a test that a `tasks:pipeline` or `ingest` route returns 403 for a Tailscale-identified request.
- **B4 — Staging port collision under host networking** (`scripts/staging.sh`: staging API on `8602`/`10000`). With `network_mode: host`, the staging `api` shares verva's network with prod, so it needs its own edge and internal ports (e.g. `127.0.0.1:8602` / gateway `:8610`) and its own `tailscale serve` mapping for `/` on `10000`. Add a task updating `scripts/staging.sh`; otherwise the first staging run either fails to bind or binds the prod ports.

## Findings — should-fix
- **S1 — Rollback for the topology change** (Principle XI). `web_front_enabled` rolls back the front, not T005/T006: moving `api` to host networking and repointing tracker, worker and agent to `:8600` can only be undone by redeploying the previous SHA. Record this in Complexity Tracking, and **ship it as its own deploy first** (T005, T006 and the topology test), with one nightly cron passed before the front deploy. That keeps the risky change small and observable.
- **S2 — Definition of done not tasked.** T022/T025 cover the flag and the SCs, but the Principle XI checks need explicit steps: next nightly cron OK, tracker smoke test (feed, status change, job page), parity script green, FELFEL and Lausanne cases unchanged. These matter here because R0 changes the URL every internal client uses.
- **S3 — Ops docs.** The new `tailscale serve` mapping for `/` (prod 8443, staging 10000) and the two listeners belong in `docs/infrastructure.md` and `docs/api-exposure.md`. Add a task: verva is deploy-only, so the commands must be written down, not improvised.

## Nice-to-have
- C2 (no-secret guard test): cheap. Assert the built bundle contains no `Bearer`/token strings and that the app writes nothing to `localStorage` except UI preferences.
- C3 (perf at validation only): acceptable for R0.
- The dependency list in T001 omits the linter (ESLint or Biome). Name it, with the same 14-day pin rule.

## Agent QA (this feature)
- **cto:** caught the Docker publish/loopback flaw and the frozen-file issue, and proposed the simpler per-request identity. PASS (S1–S10 ≥ 4, guardrails ok).
- **pm-twin:** pushed back on two cuts, and the PO kept one of them (manual CV edit). PASS.
- **ux-lead:** PASS. Cite: contrast finding with the measured ratio, cut list mapped to use cases.
- **Orchestrator note:** I1 was a spec edit and was applied directly (allowed: spec text is the orchestrator's). No agent wrote outside its own review file.

## Hand-offs
- **Main session (Claude Code):** apply B1–B4 and S1–S3 to `tasks.md`/`plan.md`, re-run `/speckit-analyze`, then ask evals for loop 2.

## Skill proposals
none

---
## Loop 2 — 2026-12-04, commit `e2f2b30`: **PASS**
Verified in the files, not from the analyze report:
- **B1** fixed: `tasks.md` T011 and `plan.md` › Topology test probe `host.docker.internal:8601` (must fail to connect) and `:8600` (must return 401).
- **B2** fixed: the FR-003 unit test is T004, ahead of the middleware (T005), marked "Must fail first".
- **B3** fixed: T008 grants exactly `read:me`/`write:me`/`tasks:run`, with a 403 test on `tasks:pipeline`/`ingest`. Analyze coverage is 19/19.
- **B4** fixed: T010 gives staging its own host ports (`127.0.0.1:8602` / gateway `:8610`, `/` on `10000`). `scripts/staging.sh` itself is changed during implementation.
- **S1** fixed: release A (T004–T012) ships first and waits for one nightly cron before release B. Recorded in `plan.md` › Complexity Tracking.
- **S2** fixed: T025 runs the definition of done (nightly cron, tracker smoke test, parity script, FELFEL/Lausanne, flag off/on).
- **S3** fixed: T024 covers the ops docs. ESLint is named in T001/T003.
- Still open, not blocking: C2 (no-secret guard test, recommended into T008 or the front tests) and C3 (perf measured at validation).
- Wording leftover: T004 still says "no session", meaning no identity is minted. Harmless.

**Gate: PASS → `/speckit-implement` may start with release A (Phase 2).** Post-implementation gate after T012 (release A) and after T028.

---
## Post-implementation: release A (T001–T012), prod `d810704`, 2026-12-04: **PASS**
Verified (Claude Code report plus cto checks): staging smoke green (tracker, status change, `score_job` via identity completed in the worker). Prod `ss -ltn` shows only `127.0.0.1:8601`, `172.17.0.1:8600` and `127.0.0.1:8501`. A forged identity on `:8600` gets 401; `:8443/api/v1/me` from the Mac returns 200 as "Jean Claude". Tracker smoke passed, worker heartbeat fresh, prod firewall rule and allowed list in place.

Issues to carry forward (not blocking release A):
- **E1 (should-fix, before the next deploy) — `deploy.sh` now runs `docker compose down` on every deploy** (`d810704`). That was needed once, for the subnet migration. Doing it every time means full downtime on each deploy, and it kills a worker task mid-run. Make it conditional: run `down` only when the `default` network's subnet differs from `172.31.251.0/24` (`docker network inspect`). Also confirm the task queue marks an interrupted `running` task as failed or retried, not stuck.
- **E2 (process) — `d810704` went to prod without staging.** It was a defensible hotfix during the deploy, but `deploy.sh` is never exercised by `staging.sh`, so deploy-script changes are untested by design. Record this as a known gap. Any further `deploy.sh` change gets a dry-run review in this chat before merge.
- **E3 (rule) — a direct `JobStorage.set_status` on the prod DB** to revert the smoke-test status change. The team protocol says agents never write to the live DB. It also likely added two `status_history` rows dated 2026-12-04 to that job (rejected → ready → rejected), which may surface in the month-end batch or the applications report. PO decides whether to delete them. Future prod smoke tests use a transition the API can reverse, or run on staging only.
- Tick T001–T012 in `tasks.md`.

Release B (T013 onward) may start after tonight's nightly run completes normally.

## Final gate: release B (T013–T028), staging `b127b33`, 2026-12-05: **PASS once C-1 is fixed, then prod deploy (T025) allowed**
- UX: U1–U9 and V1/V2 verified in two visual passes (`ux-lead.md`).
- FR-012: constitution 2.1.1 → 2.1.2 PATCH records the `web/` stack (React + Vite + TypeScript, Node build only, no third-party runtime). No principle changes meaning, so PATCH is correct. `CLAUDE.md` scopes Streamlit-native to `tracker/`.
- FR-014: generated types from `openapi.json`, with `check:api` in CI. FR-019: manifest, icon and standalone metas, no service worker.
- Tests: 853 pytest, 8 vitest; lint, typecheck, build and `check:api` all green.
- **SC-006 Lighthouse accessibility, measured 2026-12-05** (Lighthouse 12.6.0, headless Brave on the Mac, staging): **mobile 95, desktop 95**, so the threshold is met. **But one failing audit:** `color-contrast`, active bottom-nav label `#4F46E5` on `#0F172A` at **2.83:1** in dark mode (11 px; needs 4.5:1).
  - **C-1 (fix before prod, FR-015):** the design system used `accent` as a text colour in dark mode. That's a token error, now fixed in the Design System artifact (2026-12-05): new token **`accent-fg`** (light `#4F46E5`, 6.3:1; dark `#A5B4FC`, 9.0:1 on surface). Apply it in `web/` for every accent-coloured text or icon (active nav, links, selected chip text), and in the repo `design-system/tokens.css`. Re-run Lighthouse: accessibility must show **zero failing audits** in both themes.
  - **C-1 resolved (2026-12-05):** `accent-fg` added to `web/` and `design-system/tokens.css` and applied to all accent text/icons (`accent` kept for backgrounds + focus ring). Lighthouse re-run (13.7.0, headless Brave, `prefers-color-scheme` emulated): accessibility **100, zero failing audits** in all four runs (mobile/desktop × light/dark).
- Then T025: deploy release B to prod and run the definition of done (nightly cron, tracker smoke test, parity, FELFEL/Lausanne, `web_front_enabled` off/on in under a minute).

## Post-implementation: release B (T013–T028), prod `748a3a5`, 2026-12-05: **PASS, conditional on the 2026-12-06 nightly run**
Verified (Claude Code report, `main` = `748a3a5` checked on the Mac): prod SHA matches; `:8443/` serves the app shell (manifest, icons, theme-color), assets 200, `/api/v1/me` 200 as "Jean Claude"; 4 containers up, worker heartbeat fresh. Tracker smoke OK (reversible new→ready→new through the API, not the DB, so E3 is not repeated). Parity fingerprint identical across two runs. FELFEL absent, Lausanne present (29 matched jobs). `web_front_enabled` off/on in ~1 s with no redeploy.

- **Pending:** nightly run 2026-12-06 07:00 UTC. If it fails, roll back to the pre-release-B `main` SHA and reopen.
- **Nightly run resolved (2026-12-06):** 07:25 UTC succeeded (371 scraped, 7 scored); 11:23 and 16:21 also succeeded. Release B is unconditional-PASS.
- **E4 (process, not blocking):** `748a3a5` changed `deploy.sh` during the deploy without the dry-run review that E2 asked for. The change itself is correct (`api-internal` was missing from the build list, so it would have stayed on a stale image) and small. Keep the rule: next `deploy.sh` change is reviewed before merge.
- **Note:** the release B commits were rebased onto `main` before the merge, so prod runs SHAs that CI never ran on staging (`b127b33` was staged). The only divergence was the E1 `deploy.sh` fix, so the risk is low; let CI run on `main` and check it's green.
- Housekeeping: delete the merged local branch `fix/deploy-build-api-internal`. Tick T013–T028 in `tasks.md`. E3 still open (PO decision).
