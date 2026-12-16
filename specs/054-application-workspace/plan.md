# Implementation Plan: Application workspace (R2, part 1)

**Branch**: `054-application-workspace` (worktree `job_agent-054`) | **Date**: 2026-12-15 | **Spec**: [spec.md](spec.md)

**Input**: `specs/054-application-workspace/spec.md` (PO scope and clarifications 2026-12-15, plan-review answers 2026-12-16), approved mockups (`mockups/README.md`), `reviews/cto.md` (approved with conditions C1 to C7, folded in below; PO answers P1 to P3 applied). Next: `/speckit-tasks` (done), evals gate.

## Summary

Make Prepare work from the phone. A new service **`cv-runner`** on verva (the same repo, an image target with Node, LibreOffice, Carlito and poppler) consumes two new task types, `cv_prepare` and `cv_resume`, and runs the existing LangGraph CV agent **one segment per task** (start to the next stop, then exit; the checkpointer holds the state, so a run can wait days at a gate without holding a worker or the pipeline lock). The analysis gate (CLI gate 1) is answered by one pure function from the PO's directions, and the run stops early only for a blank title or company or a flagged contact profile. The approval gate is answered in the app. Each render becomes an immutable, hashed **version**; the app shows it as **server-rendered page images** (`pdftoppm`, cached per version) and downloads the exact PDF. State lives in two user-space tables (`application_runs`, `application_versions`) written by the runner process, never by the agent (boundary kept). Behind a server flag (`cv_prepare_enabled`) and `web_actions_enabled`; the CLI stays as fallback.

The key decision (R1 in research.md): **run on verva, not on the Mac**, gated by a first spike (go/no-go). Two facts shaped the rest. The GitHub repo is **public** and the render harness hard-codes the PO's contact details: the PO decided (2026-12-16) that **personal data moves into the database** (new user-space record `cv_identity`: contact blocks and photo, served by the API like the master CV) and the **harness becomes generic and is committed** (`render/`), so nothing personal sits on disk outside the DB and the data volume. And the master's photo was an absolute Mac path that a container would silently drop: the renderer now takes the photo from the identity and fails loudly if it is missing.

## Technical Context

**Language/Version**: Python 3.11 (core, api, cv_agent, runner); TypeScript/React 18 + Vite (`web/`); Node 20 in the `cv` image only for the harness.

**Primary Dependencies**: existing: FastAPI/pydantic, LangGraph + `SqliteSaver`, `httpx`. New in the `cv` image only: Node, `docx` (installed at build), LibreOffice Writer, `fonts-crosextra-carlito`. New in the `cv` image: poppler-utils (`pdftoppm`). **No new `web/` dependency** (PO chose server-rendered page images over pdf.js).

**Storage**: SQLite, expand-only: tables `application_runs`, `application_versions`; column `job_applications.approved_version`. Also `cv_identity` (user space). Files on the existing `job_data` volume under `cv_outputs/`, `cv_versions/` (PDF, DOCX, `review.json`, page images).

**Testing**: pytest (storage, API, runner with a stub harness, parity, sentinel), vitest, a11y, one container spike, staging run on the exact SHA with the real LLM.

**Target Platform**: verva Docker Compose (`cv-runner` new; `api`, `worker`, `tracker`, `agent` unchanged in role) + phone over tailnet.

**Project Type**: monorepo web service + agent + web front.

**Performance Goals**: a run is minutes of agent time; the PO's time to the analysis decision under 2 min (SC-001). Segment timeout 20 min; one run at a time.

**Constraints**: tailnet only; no document text in logs, task events, task errors or API errors (SC-004); the agent never imports `core.storage`; agents never write the live prod DB without the PO's go; no personal data in git (public repo); app operational after every step.

**Scale/Scope**: one user, a few applications a month; 3 tables, 1 router (about 11 routes), 1 runner module, 1 pure gate module, 1 generic harness, 1 image target, 8 mockup screens.

## Constitution Check (v2.1.3 on `main`)

*Gate before research, re-checked after design.*

| Principle | Verdict | Notes |
|---|---|---|
| **I** Filet large | Pass (n/a) | No ingestion or filtering. |
| **IV** Structure déterministe, prose LLM | Pass | The gate-1 answer is a pure function (title, company, flag → proceed or stop), never the LLM. Contact profile stays computed by `geo_ch`. The PO decides at every gate; nothing is sent to an employer (FR-010). |
| **V** Modification chirurgicale | Pass with note | `core/cv_agent/*` and `core/storage.py` are on the "NEVER modify" list **unless the spec concerns them**; this one does. Touched: `renderer.py` (identity from the API, generic harness path, fail-loud photo/identity check), `api_client.py` (two GETs), `cli.py` (use the shared gate function for parity), new `app_gate.py` and `driver.py`. `graph.py`, `nodes.py`, `select.py`, `lint.py` are **not** modified. `storage.py`: new tables/methods and `claim_next_task(types)` (default unchanged). |
| **VII** Sécurité d'abord | Pass with conditions | No new listener. Tokens unchanged for the agent; new routes use `write:me` + `tasks:run`. Subprocess env allow-list. **Public repo**: no personal data in git; contact details and photo live in the DB (`cv_identity`) and a pattern-based guard test enforces it. Container hardened (root with all capabilities dropped, no-new-privileges, read-only root, tmpfs, memory limit, no ports; C1 as amended) and the subprocess environment is an explicit, tested allow-list (C2). Secrets never logged; document text never in events/errors (R7, sentinel test). |
| **VIII** Scrapers purs | Pass (n/a) | Same spirit: the gate function and the summary builder are pure. |
| **X** Catalogue / espace utilisateur | Pass | Runs, versions and files are user space, keyed by `user_id`; nothing on `jobs`/`companies`; isolation test with two users (rows and files). |
| **XI** Migration progressive | Pass | Expand-only; backup before deploy (extended to `cv_outputs/` and `cv_versions/`); flag `cv_prepare_enabled`, rollback without redeploy (stop the container, or flag off); DoD: nightly run, tracker smoke, parity script, FELFEL/Lausanne. |

Known tensions recorded: (1) the runner process uses `JobStorage` while the agent subprocess does not: the boundary test keeps covering `core/cv_agent/`, the runner lives in `core/cv_runner.py`; (2) FR-003's "the CLI can still answer a run started in the app" holds only through `docker compose exec cv-runner …` because the checkpointer lives on verva (OP9). No Complexity Tracking entries.

**Post-design re-check**: still pass. One coupling added: the runner reads `review.json` from the volume to build the summary; it is a plain file contract, tested with a fixture.

## Design decisions (detail in research.md, data-model.md, contracts/)

1. **Where it runs** (R1): `cv-runner` container on verva; Option B (Mac consumer) rejected for availability and new protocol surface; the driver stays API-only so B remains a possible fallback.
2. **Segments, not long tasks** (R3): `cv_prepare`/`cv_resume`; `claim_next_task(types)`; thread id `app-<run_id>`; Retry continues from the last checkpoint.
3. **Gate 1** (R4): pure `decide_analysis`; proceeds unless title/company blank or contact flag; Stop never sends `abort` (it would archive the job); pre-flight stop for blank title/company; `gate_seq` makes decisions idempotent across devices.
4. **State** (R5, data-model): `application_runs`, `application_versions`, `approved_version`; the runner persists `CV_EVENT` control lines; the agent writes nothing to the DB.
5. **Files** (R6): immutable per-version copies with sha256; page images rendered by `pdftoppm` after each version (never in a handler), served as PNG by id; Download is the exact PDF; Nextcloud publish unchanged.
6. **Identity and harness** (R2): `cv_identity` table, API read routes, import script run by the PO; generic committed harness `render/` reads identity from the data file; fail loud; Mac parity check before the old harness is retired.
7. **Web**: the eight approved boards under `web/src/features/application/`; polling every 3 s while a run is active; actions behind `web_actions_enabled` and `cv_prepare_enabled`; "Needs you" badge and ordering on the Applications list.

## Project Structure

### Documentation

```text
specs/054-application-workspace/
├── spec.md  plan.md  research.md  data-model.md  quickstart.md
├── contracts/prepare-api.md
├── mockups/README.md
└── tasks.md            # next step (/speckit-tasks), not created here
```

### Source code (planned)

```text
core/cv_agent/app_gate.py        # pure decide_analysis(payload, directions, fixes)
core/cv_agent/driver.py          # app driver: run one segment, print CV_EVENT lines
core/cv_agent/cli.py             # uses app_gate for the same decision shape (parity)
core/cv_agent/renderer.py        # identity from API, HARNESS_DIR, fail-loud
core/cv_agent/api_client.py      # get_cv_identity(), get_cv_identity_photo()
render/render_cv.js  render/package.json   # generic harness (no personal strings), committed
scripts/cv_identity.py           # pack (Mac) and import - (api container, PO runs it)
api/routers/cv_identity.py       # GET /v1/me/cv-identity[/photo]
core/cv_runner.py                # claim cv_* tasks, run driver (scrubbed env), persist events/versions
core/worker.py                   # --types filter; default excludes cv_*
core/tasks.py                    # TASK_TYPES += cv_prepare, cv_resume; timeouts; command_for
core/storage.py                  # tables, state-machine methods, claim_next_task(types)
api/routers/preparation.py       # routes of contracts/prepare-api.md
api/schemas.py  api/openapi snapshot  web/src/api-types.d.ts
Dockerfile                       # target `cv` (Node, docx from render/package.json, LibreOffice Writer, Carlito, poppler)
docker-compose.yml               # service cv-runner (hardened, C1)
scripts/staging.sh  scripts/deploy.sh  scripts/backup_db.py   # cv-runner, backup of cv dirs
web/src/features/application/    # Prepare sheet, Progress, Fix, Review (+Changes, Versions, Revise), Ready
web/src/features/applications/   # badge and ordering
tests/fixtures/cv_identity/        # synthetic identity + synthetic photo (no personal data)
tests/test_no_personal_strings.py # guard (patterns + optional local literal file)
```

## Test strategy (tests first; red-by-design tasks ticked, committed with the task that makes them green)

- **Pure**: `decide_analysis` over every row of the R4 table; summary builder on a synthetic `review.json` fixture; `CV_EVENT` parser rejects unknown keys.
- **Storage**: state machine transitions; **one active run per job under concurrent calls** (two connections, one winner); `gate_seq` stale decision gets 409; versions immutable; one approved per job; user isolation (rows); `claim_next_task(types=…)` default unchanged and filtered path; `approved_version` never nulled by other application writes.
- **API**: scopes (403), 202/200/409/422 matrix, stale decision, file streaming (owner only, no path from request, ETag = sha256), error bodies never echo directions/notes, guard allow-list and "no SQL in api"; OpenAPI snapshot and types regenerated deliberately.
- **Agent/runner**: **parity** (SC-003): CLI and app produce the same `Command(resume=…)` dicts and the same final state for the same inputs with the LLM stubbed; Stop never calls `abort`; the pre-flight stop; segment runs on the stub harness produce a version with the expected hashes; fail-loud on missing photo/harness/master; `core/cv_agent/` boundary test stays green; `lint.py`/`select.py`/`graph.py`/`nodes.py` have no diff.
- **Sentinel (SC-004)**: a sentinel string in the master, job description, directions and notes appears in no task event, no task error, no log record, no API error body.
- **Web**: pure TS tests for the view models (step list, badge order, tab content from a synthetic summary), source checks (titles inside `feed__header`, as 052), a11y audit light/dark mobile/desktop (SC-005).
- **Identity and harness**: identity validation, import script (refuses without a fresh backup, prints no values), API read routes (scope, 404, no values in logs or errors), renderer fail-loud (no identity, no photo, no harness), data file carries `identity`/`contact_block`/`photo`/`contact`, `review.json` and the summary strip them, lint checks ignore the extra keys with `lint.py` unchanged, generic harness output equals the old harness output for the same data (Mac parity, PASS/FAIL).
- **Guard (R2)**: `tests/test_no_personal_strings.py` fails on a phone number, an email outside the allow-list, a `.cv_pipeline` path or an absolute home path in `render/`, `core/cv_agent/`, `tests/fixtures/`; reads an optional gitignored literal-strings file when present.
- **Hardening (C1, C2)**: compose file test for the security keys of `cv-runner`; subprocess environment test with a sentinel secret.
- **Backup (C5)**: backup script test: checkpointer, `cv_outputs/`, `cv_versions/` included, page cache excluded.
- **Live/known case** (Principle VI): staging run on FELFEL/Lausanne with the real LLM, `CV_PUBLISH=off`; the spike (R11) on the synthetic fixture.

## Evals gate

Required before `/speckit-implement`: API/schema (two tables, new router, task types), cv_agent behaviour (renderer check, gate function, driver) and UI/`web/` (mockups approved 2026-12-15). Order: **CTO review of this plan** → `/speckit-tasks` → evals gate (spec, plan, tasks) → implement → post-implementation evals stop → merge approval stop.

## Release process (full, per CLAUDE.md)

Spec branch, commit at every green point (`ruff check .` and the suite). Phases, app operational after each:

1. **P0 spike** (no product code beyond the generic harness and the image target): pass criteria in research R11, written before running. **GO/NO-GO stop for the PO** (a miss on any criterion is NO-GO and Option B is re-planned).
2. **P1** storage + tasks + `claim_next_task(types)` + pure gate + renderer fail-loud, all tests, no behaviour change.
3. **P2** API router + schemas + OpenAPI/types (flag off by default).
4. **P3** driver + runner + compose service + staging.sh support; staging run on a real LLM.
5. **P4** web screens (read-only first, then actions).
6. **P5** release: CI green on the exact SHA, staging on that SHA from the latest prod backup with LinkedIn off, ff-only merge (PO approval), backup, `scripts/deploy.sh` (build includes the new image target), SHA and `tailscale serve` check. **PO steps on prod before first use** (agents do not write prod): the master imported (spec 052), the **CV identity imported** (`scripts/cv_identity.py`, from the Mac over ssh, as for the master; checklist in `docs/cv-identity.md`), `.env` has the Nextcloud and LLM settings (names verified), `cv_prepare_enabled` on. The Mac parity check of the generic harness is done before this.

## Risks

| # | Risk | Mitigation |
|---|---|---|
| R-1 | Personal data (contact details, photo) ends up in the **public** repo or the image | Personal data lives in the DB (`cv_identity`); the committed harness is generic; pattern-based guard test plus an optional local literal file (the literals themselves are never committed) |
| R-2 | A CV is rendered **without the photo or with blank contact details** silently | Renderer fails loudly when the identity or its photo is missing; spike criterion 3 checks the photo is in the output |
| R-3 | PDF differs from today's (fonts, page breaks) | Carlito installed (same face as the Mac PDFs); spike compares fonts and page count; the PO checks the first real PDF |
| R-4 | Page images are blurry or slow on the phone | 2× PNG per page, cached per version; checked on the PO's phone at the P4 stop; Download gives the exact PDF |
| R-5 | Document text leaks through `task_events`, `tasks.error` (last 20 lines) or logs | Driver prints control lines only; failures print class + plain message; sentinel test (R7) |
| R-6 | A Stop archives the job (`abort` path) | Stop never resumes the graph; test asserts the job status is unchanged |
| R-7 | A stale checkpoint is resumed by a new Prepare | Thread id per run |
| R-8 | Two devices answer the same gate | `gate_seq` compare-and-set, 409 with the new state |
| R-9 | Old worker claims `cv_*` tasks and fails them | `claim_next_task(types)` on both consumers; test |
| R-10 | Image size and build time slow every deploy | Measured in the spike; Node/LO layers are early and cache; threshold set at the spike (OP12) |
| R-11 | Prod master not imported yet / `api` mode unproven | Hard dependency on 052 P6; the runner forces `CV_MASTER_SOURCE=api` and fails at start with "Import or fix your master CV" |
| R-12 | Versions lost (they are the record of what was sent) | Deploy backup extended to `cv_outputs/`, `cv_versions/` and the checkpointer; Nextcloud copy continues |
| R-13 | LLM cost per run unnoticed | One run costs the same as the CLI's; no auto-retries beyond the agent's existing bounded loop |
| R-14 | The generic harness renders differently from the current one | Mac parity check on `document.xml` hashes for the same data before the old harness is retired; PASS/FAIL only |
| R-15 | The runner is compromised through Node or LibreOffice | C1 hardening, C2 env allow-list, no listener, the docx is generated by our harness from JSON (never an uploaded file) |

## Open points (options and recommendation)

| # | Question | Options | Recommendation |
|---|---|---|---|
| OP1 | Where the agent and renderer run | A: `cv-runner` on verva. B: the Mac consumes queued tasks. See research R1. | **A**; the spike is the GO/NO-GO |
| OP2 | Runner topology | A: worker variant with DB access, subprocess env scrubbed (rec). B: isolated volume + API claim protocol | **A**: surgical; B when a second user exists |
| OP3 | Harness and personal data | **Decided by the PO (P1, 2026-12-16)**: contact blocks and photo in the DB (`cv_identity`), generic committed harness; the host mount is dropped | done; this is the plan |
| OP4 | PDF preview on a phone | **Decided by the PO (P2): server-side page images** (`pdftoppm`, PNG per page, cached per version); Download keeps the exact PDF | done; no pdf.js |
| OP5 | Progress transport | A: poll every 3 s while active (rec). B: SSE (exists from 043) | **A**: simple, testable, enough for minutes-long runs |
| OP6 | Stop semantics | A: mark stopped, never `abort` (rec). B: `abort` (archives the job) | **A** (matches the spec: job stays in To prepare) |
| OP7 | Flag | A: `cv_prepare_enabled` config key in `/v1/me` (rec). B: only `web_actions_enabled` | **A**: server-side rollback without redeploy |
| OP8 | Contact-flag stop timing | A: at the gate after two cheap LLM calls (rec). B: pre-flight via a duplicate of `resolve_reference` | **A**: no duplicated logic; cost is cents and rare |
| OP9 | FR-003 wording | **Decided by the PO (P3): amended**: the CLI answers app runs through `docker compose exec cv-runner` | done (spec FR-003) |
| OP10 | Nextcloud publish cadence | A: every render, as today (rec). B: only on approval | **A**: spec FR-008 "as today"; the same folder is overwritten per pass |
| OP11 | Revision cap in the app | A: none; the PO decides (as CLI gate 2) (rec). B: cap at N | **A** |
| OP12 | Image size threshold | A: accept up to about 1 GB extra (rec). B: stricter | **A**; measured at the spike |

## CTO conditions folded in (reviews/cto.md, no re-review)

| # | Condition | Where |
|---|---|---|
| C1 | Harden `cv-runner`: **amended by the PO after the spike**: root with `cap_drop: ALL`, `no-new-privileges`, read-only root with tmpfs, memory limit, no ports (the volume is root-owned); compose file test | research R10, test strategy, tasks |
| C2 | Explicit, tested subprocess environment allow-list; sentinel secret test | research R10, tasks |
| C3 | Spike pass criteria written before running: page count, Carlito, photo, page-1 visual diff, image size; a miss is NO-GO | research R11, tasks (spike first, STOP) |
| C4 | Provisioning is a PO step with a checklist; **revised by P1**: the harness is committed and generic, personal data is in the DB, so the PO step is the CV identity import (`docs/cv-identity.md`, read-only check) and no personal data is on disk outside the DB and the volume | research R2, quickstart 11, tasks |
| C5 | Backups and retention: checkpointer, `cv_outputs/`, `cv_versions/` in the deploy backup with a test; checkpointer is as sensitive as the DB; retention stated | research R6, tasks |
| C6 | Deploy in the fixed order; new tables in `SCHEMA` and the drift audit; staging from the newest prod backup with LinkedIn off first | research R13, release process |
| C7 | Runner prerequisite guard: `CV_MASTER_SOURCE=api` forced, plain-words failure if no master (and no identity) | research R12, tasks |
