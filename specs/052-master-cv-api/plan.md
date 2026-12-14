# Implementation Plan: Master CV behind the API

**Branch**: `052-master-cv-api` (worktree `job_agent-052`) | **Date**: 2026-12-14 | **Spec**: [spec.md](spec.md)

**Input**: `specs/052-master-cv-api/spec.md` (clarified 2026-12-14), approved mockups (`mockups/README.md`). For CTO review before `/speckit-tasks`.

## Summary

Move the master CV from a hand-edited file on the Mac into a **versioned, user-space record behind the API**, read by the app and by every CV-agent reader through one source. Stored content gets stable ids; a pure `to_legacy()` regenerates the exact file shape, so `select_cv`, lint, the prompt anchor and the render harness stay **unchanged** and parity (SC-001) is provable byte for byte. Saves are append-only versions with optimistic concurrency (`BEGIN IMMEDIATE`, `based_on`). The agent pins one version per run and records it on the application. The file stays as a read-only export and fallback behind an agent env switch (`CV_MASTER_SOURCE`), rollback without redeploy. The PO's em dash decision is implemented by **aligning the lint**, not the save (research R1).

## Technical Context

**Language/Version**: Python 3.11 (core, api, cv_agent); TypeScript/React 18 + Vite (`web/`).

**Primary Dependencies**: existing only: FastAPI/pydantic (api), SQLite via `JobStorage`, `requests`/`httpx` in `AgentClient`. No new dependency.

**Storage**: SQLite, two additive changes: table `master_cv_versions` (user space), nullable column `job_applications.master_version`. Expand only; no contract step.

**Testing**: pytest (storage in-memory, API contract/auth/isolation/guard/openapi, cv_agent select/lint/boundary), `web` lint/typecheck/vitest, parity script, staging run on the exact SHA.

**Target Platform**: verva (Docker: api, worker, tracker, agent cron) + dev Mac (CV agent CLI, render harness) + phone (web front, tailnet).

**Project Type**: monorepo web service + CLI agent + web front.

**Performance Goals**: master ~10.6 KB; reads/writes are single-row; the agent adds one GET per run.

**Constraints**: tailnet only; master content never logged; no LLM and no long work in a handler; the agent must not import `core.storage` (boundary test); app operational after every step.

**Scale/Scope**: one user, tens of versions, 5 screens, 1 new router, 1 pure module, 1 one-time script.

## Constitution Check (v2.1.2 in this worktree; amendment 2.1.3 lives on spec 048 and does not change these principles)

*Gate before research, re-checked after design.*

| Principle | Verdict | Notes |
|---|---|---|
| **I** Filet large, point de filtrage unique | Pass (n/a) | No ingestion, no filter. The master is not a filter; the agent's *selection* stays deterministic and unchanged. |
| **IV** Structure déterministe, prose LLM uniquement | Pass | The LLM never edits the master (out of scope: no "improve this bullet"). Validation, summaries and export are pure functions. |
| **V** Modification chirurgicale | Pass with note | `select.py` and the lint logic are untouched; the only lint change is `_check_em_dash` ignoring exact master strings (+ its test). `load_master()` keeps its name and legacy return shape. `core/storage.py` and `core/cv_agent/*` are on the "NEVER modify" list **unless the spec concerns them**: this spec does, explicitly. |
| **VII** Sécurité d'abord | Pass | Scopes `read:me`/`write:me`, tailnet, least privilege; agent token needs `read:me` only. Content never logged (R8); 422 does not echo input. |
| **VIII** Scrapers pure, plan injection | Pass (n/a) | No scraper. Same spirit kept: `validate`, `to_legacy`, `from_legacy`, `summarize_diff` are pure and DB-free; the agent gets the master by injection from the client. |
| **X** Catalogue partagé / espace utilisateur | Pass | Master is user space: every row keyed by `user_id`; nothing on `jobs`/`companies`; isolation test between two users. |
| **XI** Migration progressive | Pass | Expand-only schema; backup before deploy; flag = `CV_MASTER_SOURCE` (default `file`), rollback without redeploy; read endpoint always on and harmless; DoD: nightly run, tracker smoke, parity script, SC-006. |

Known tension recorded: the `core/cv_agent/` boundary test forbids storage imports, so the agent gets the master through `AgentClient` only (consistent with its design). No Complexity Tracking entries.

**Post-design re-check (after Phase 1)**: still pass. The one new coupling, `core.master_cv` imported by both `api` and `cv_agent`, is a pure module with no storage import (guard test added).

## Design decisions (detail in research.md and data-model.md)

1. **Storage**: append-only `master_cv_versions(user_id, version, content, hashes, author, based_on, summary, created_at)`, current = `MAX(version)`; one transaction (`BEGIN IMMEDIATE`) per save (R3).
2. **Shape**: v2 content with ids and per-role bullets carrying `use`; `to_legacy`/`from_legacy` are exact inverses; unknown top-level keys preserved in `extra` (R4).
3. **API**: five routes under `/v1/me/master-cv`; whole-document `PUT` with `based_on`; 409 on stale, 422 with per-field `{path, message}` (contracts/).
4. **Agent**: one fetch per run, pinned `master_version`, resume reads that exact version; `CV_MASTER_SOURCE=file|api`; export file refreshed atomically with a hash sidecar; hand-edit drift stops the run (R5, R6).
5. **Lint alignment** (the PO's question): `_check_em_dash` ignores exact master strings; save-time validation keeps `spaced_dash` and drops em dash (R1, OP5).
6. **Migration**: one-time script run **in the api container on verva**, file content over stdin (the file lives on the Mac only), `author="migration"`, parity check printing hashes and counts only (data-model.md).
7. **Web**: five screens from the approved boards under `web/src/features/master-cv/`, editing behind `web_actions_enabled`; OpenAPI snapshot and generated types change in the same commit (R9).

## Project Structure

### Documentation

```text
specs/052-master-cv-api/
├── spec.md  plan.md  research.md  data-model.md  quickstart.md
├── contracts/master-cv-api.md
├── checklists/requirements.md  mockups/README.md
└── tasks.md            # next: /speckit-tasks (not created here)
```

### Source code

```text
core/master_cv.py                  # NEW pure: validate, to_legacy, from_legacy, summarize_diff, canonical dump + hashes
core/storage.py                    # + master_cv_versions table, get/list/save_master_cv, master_version on applications
api/routers/master_cv.py           # NEW router (included under /v1/me)
api/schemas.py  api/openapi.json   # additive: MasterCV*, ApplicationUpdate/Application.master_version
core/cv_agent/api_client.py        # + get_master_cv(version=None)
core/cv_agent/renderer.py          # load_master() source switch, atomic export, drift guard (return shape unchanged)
core/cv_agent/nodes.py + state.py  # pin master_version once per run; pass to set_application
core/cv_agent/lint.py              # _check_em_dash ignores exact master strings (R1)
scripts/master_cv.py               # NEW one-time import/show/export-hash CLI (counts and hashes only)
web/src/features/master-cv/        # NEW five screens; web/src/lib/api-types.d.ts regenerated
tests/                             # test_master_cv_model/_storage, test_api_master_cv, lint + parity + boundary updates
docs/                              # runbook: migration, switch, rollback (docs/master-cv.md)
```

**Structure Decision**: extend the existing monorepo seams (`core` domain, `api` router, `cv_agent` client, `web` feature folder); no new package, no new dependency.

## Test strategy (tests first; red-by-design tasks ticked, committed with the task that makes them green)

- **Pure**: round trip `to_legacy(from_legacy(x)) == x` on a real-shaped fixture (including the optional-bullets-by-title re-keying and a role rename); every validation rule with its message; summary never contains bullet text.
- **Storage**: import v1; save chain; **concurrent** saves via two connections (one winner, one conflict, SC-003); no-op save; immutability (no UPDATE path); user isolation.
- **API**: scopes (403), 404 before migration, 409 body, 422 body without echo, history list, version read; **sentinel test**: content never in `caplog` or error bodies; guard allow-list and "no SQL in api" tests; OpenAPI snapshot regenerated deliberately.
- **Agent**: select parity (`select_cv` on file master vs on `to_legacy(api master)` identical); rendered data parity with the LLM stubbed (SC-001); pinned version used across the three nodes and on resume; drift guard; boundary test stays green; `master_version` stored on the application.
- **Lint**: em dash in a master bullet passes, in an LLM profile fails, spaced dash on save refused.
- **Web**: component tests for the overview, role editor, list editor (cap 10), conflict banner; a11y audit on the new screens, light/dark, mobile/desktop (SC-005).
- **Live/known case** (Principle VI): migration PASS on staging with the real master (hash equality); a staging agent run on a known posting (FELFEL/Lausanne) in both modes.

## Evals gate

Required before `/speckit-implement`: API/schema (new table and column, new router and scopes), cv_agent behaviour (master source, lint change) and UI/`web/` (mockups approved 2026-12-14). Order: **CTO review of this plan** → `/speckit-tasks` → evals gate (spec, plan, tasks) → implement → post-implementation evals stop → merge approval stop.

## Release process (full, per CLAUDE.md)

Work on the spec branch; commit at every green point (`ruff check .` and the suite). Phased delivery, app operational after each:

1. **P1** pure module + storage + tests (no behaviour change anywhere).
2. **P2** API router, schemas, OpenAPI + web types; scopes; log/sentinel tests.
3. **P3** migration script + parity on staging; **backup of the prod DB before deploy** (schema change).
4. **P4** agent reader, pin, export/drift guard, lint alignment; default `CV_MASTER_SOURCE=file`.
5. **P5** web screens (read-only first, then editing behind `web_actions_enabled`).
6. **P6** prod: migrate (stdin in the api container), parity PASS, flip the agent to `api` for one real application, then default.

Each release: CI green on the exact SHA (`tests` and `web`), staging on that SHA built from the latest prod backup with LinkedIn off before any probe, ff-only merge, `scripts/deploy.sh`, `git rev-parse HEAD` equals the merged SHA, `tailscale serve status` lists `tcp 8501` and `https 8443 /api`, then nightly run, tracker smoke, parity script, FELFEL/Lausanne. Merge needs the PO's approval; no deploy without the PO's go.

## Risks

| # | Risk | Mitigation |
|---|---|---|
| R-1 | A saved master text fails the lint and retries cannot fix it (em dash, spaced dash) | Lint alignment for em dash; `spaced_dash` validated on save; tests both ways |
| R-2 | File and DB drift (hand edit, or app edit while the agent reads the file) | Hash sidecar, drift stops the run in `api` mode, warning in `file` mode, switch documented |
| R-3 | A save mid-run makes nodes disagree (`verbatim_from_master`) | One fetch per run, pinned version, resume reads the pinned version |
| R-4 | `optional_bullets` re-keying loses or orphans a bullet | `from_legacy` errors on orphan keys, round-trip test on the real master, hash parity gate |
| R-5 | Master text leaks via logs or 422 bodies | Loose body + custom validation, only ids/sizes/versions logged, sentinel test |
| R-6 | OpenAPI/web types out of sync fail the `web` CI (seen on 051) | Regenerate both in the same commit; checklist item |
| R-7 | Staging DB carries LinkedIn on (seen on 051) | Build staging from the latest prod backup and switch LinkedIn off before any probe |
| R-8 | `render_cv.js` still reads the file | The export stays next to the harness in the legacy shape; harness untouched |
| R-9 | CI gate blocks pushes from a worktree (`ci_gate.py` checks the checkout's HEAD) | Known; on the cleanups list; push from a green checkout |

## Open points (options and recommendation)

| # | Question | Options | Recommendation |
|---|---|---|---|
| OP1 | Storage | A: DB table (rec). B: versioned files | **A** (R3) |
| OP2 | Write granularity | A: whole-document `PUT` + `based_on` (rec). B: section `PATCH` with merge | **A**: central validation, solo user; B adds merge rules for no gain |
| OP3 | Where the source switch lives | A: agent env `CV_MASTER_SOURCE` (rec). B: platform `config` key surfaced in `GET /v1/me` | **A**: the agent runs on the Mac, no schema change to `/v1/me`; B only if the web must show which source is active |
| OP4 | How the one-time import runs | A: script in the api container, file over stdin (rec). B: PUT from the Mac with a special author | **A**: author `migration` stays server-only; no file on verva |
| OP5 | `spaced_dash` on save | A: validate on save (rec). B: drop it on save and exempt master strings in the lint like em dash | **A**, **PO to confirm**: FR-005 says "same rules as the lint"; B is also coherent but removes a guard on the PO's own wording |
| OP6 | Open-ended date (`Jan 2024 – Present`) | A: allow `Present` (rec if the PO uses it). B: ranges only | **PO to confirm**; the real master has none today |
| OP7 | Ids | A: deterministic at migration, random after (rec). B: all random | **A**: idempotent, testable import |
| OP8 | Default of `CV_MASTER_SOURCE` after P6 | A: `api` after one clean prod application (rec). B: keep `file` until the PO says | **A**, flipped by the PO |
| OP9 | Version on old applications | A: leave `NULL` (rec). B: back-fill with 1 | **A**: nothing is known about the past |
