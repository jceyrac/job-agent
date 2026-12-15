# Tasks: Master CV behind the API (spec 052)

**Input**: `spec.md` (clarified, PO answers 2026-12-14), `plan.md` (cto S1-S7 folded in), `research.md`, `data-model.md`, `contracts/master-cv-api.md`, `quickstart.md`. Branch `052-master-cv-api`, worktree `/Users/jeanclaudevd/AI-Suite/job_agent-052` (never the 048 checkout).

**Rules for every task**
- Tests first. A task that is red by design is ticked but committed together with the task that makes it green. Commit at every green point (`ruff check .` and `python -m pytest tests/`); run `git branch --show-current` before each commit; explicit paths; trailer `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
- **`core/cv_agent/lint.py` has no diff** (PO, B1). `select.py` has no diff. `core/storage.py` and `core/cv_agent/*` may change only as listed here.
- **Master content never in logs, output, 422 bodies or test failure messages beyond ids, sizes, versions, counts, hashes.** Fixtures use synthetic text with a sentinel string; the real master is never committed.
- Agents never write the live prod DB. The prod import is run by the PO (S1). Staging is built from the latest prod backup and `scraper.linkedin.enabled=false` is set before any probe.
- OpenAPI snapshot and `web/src/lib/api-types.d.ts` regenerate in the same commit (`npm run generate:api`).
- `ci_gate.py` checks the checkout's HEAD: push from a checkout whose HEAD is green (known cleanup, not part of this spec).

**Format**: `- [ ] T### [P?] [US?] Description with file path`. Stops are marked **STOP**.

## Phase 1: Setup

- [X] T001 Baseline in the worktree: `git branch --show-current` is `052-master-cv-api`; `ruff check .` and `python -m pytest tests/` green; record the passing count in the first commit message.
- [X] T002 [P] Create synthetic fixtures `tests/fixtures/master_cv/legacy_master.json` (same key set and shape as the real file: 6 roles, 3 optional roles, 7 competencies, optional_bullets keyed by role title, 3 education, 1 optional education, 4 languages, 2 interests, `_note`, `contact`, plus one unknown extra key) with a sentinel string `SENTINEL-052` in one bullet; and `tests/fixtures/master_cv/README.md` stating "synthetic, never real content". No real text.

## Phase 2: Foundational (blocks every story)

**Goal**: the pure module, the storage, the migration script. App and agent behaviour unchanged.

### Pure module (tests first)
- [X] T003 [P] Write `tests/test_master_cv_model.py` (RED): `to_legacy(from_legacy(x)) == x` for the fixture, parsed and as canonical bytes with equal SHA-256 (FR-008); optional bullets re-attached by role title; a rename keeps bullets attached (FR-004); orphan optional-bullet key raises an error naming the key, not the text; unknown top-level keys survive via `extra`; deterministic ids at import (same input, same ids; duplicates distinct by position, OP7); `summarize_diff` names sections and counts and never contains the new text (sentinel absent).
- [X] T004 [P] Write `tests/test_master_cv_validate.py` (RED): each FR-005 rule with its per-field `{path, message}` and no echo of submitted text: em dash refused in title, profile, competencies, role title/dates/sub/bullets and education; spaced hyphen or en dash refused in profile, competencies and bullets (and allowed in dates, role title, sub, education); dates accept `Jan 2021 – Sep 2021` and `Jan 2024 – Present`, refuse other shapes; at most 10 competencies (11 refused); required fields; at least 1 role; interests non-empty; banned phrases from `lint_config.BANNED_PHRASES`; **cross-check**: a content that passes `validate` renders (via `to_legacy` then the existing assembly shape) a CV for which `lint._check_em_dash` and `lint._check_spaced_dash` pass, and every content `validate` refuses for those two rules fails the matching lint check (the two rule sets cannot drift). Import mode returns per-rule counts (S3) with today-shaped fixture = 0 each.
- [X] T005 Implement `core/master_cv.py` (pure, no storage import, no I/O): `from_legacy`, `to_legacy`, `validate(content, mode="save"|"import")`, `summarize_diff`, canonical dump and hashes, id assignment. Makes T003 and T004 green. Commit with T003/T004.

### Storage (tests first)
- [X] T006 Write `tests/test_master_cv_storage.py` (RED, in-memory DB): import as v1 with author `migration`; save chain `based_on` 1→2→3; **two connections saving concurrently on the same `based_on` give exactly one winner and one conflict** (SC-003); identical content returns the current version with no new row **even with a stale `based_on`** and is tested before the conflict (S4); a stale different save raises the conflict and writes nothing; no UPDATE or DELETE path exists (immutability, FR-002); user A cannot read user B's versions (Constitution X); `save_application` and the application update **never null `master_version`** when it is omitted, and store it when given (S5, FR-006); import refuses when any version exists (S1); **A1:** both `master_cv_versions` and `job_applications.master_version` are declared in `core.storage.SCHEMA`, and `tests/test_schema_drift.py` gains two cases running the 049 drift audit (`core/schema_drift.py`) on (a) a fresh DB and (b) a pre-052 DB after migration, both reporting no drift.
- [X] T007 Implement in `core/storage.py` (spec 052 explicitly concerns it): table `master_cv_versions` and nullable `job_applications.master_version` **declared in `SCHEMA` (A1)** and added to existing DBs via an idempotent `_migrate_master_cv` (expand only), plus `get_master_cv(version=None)`, `list_master_cv_versions()`, `save_master_cv(based_on, content, author)` using `BEGIN IMMEDIATE`, `import_master_cv(content)`; `master_version` carried through `save_application` / `get_application` without nulling. Makes T006 green.
- [X] T008 [P] Boundary guards in `tests/test_cv_agent_boundary.py` and a new `tests/test_master_cv_purity.py`: `core/master_cv.py` imports no `core.storage`, no `sqlite3`, no network; the agent imports only `core.master_cv` and `api_client`; `lint.py` and `select.py` are byte-identical to `main` (compare git blob hashes recorded in the test, updated only by a deliberate spec).

### Migration script and runbook (S1, S3)
- [X] T009 Write `tests/test_master_cv_script.py` (RED): `import -` reads stdin, refuses a second v1, refuses without a DB backup younger than 1 hour (existing backup mechanism under `data/backups`), prints the per-rule import report (S3, all 0 for the fixture, report shape asserted), prints PASS with equal export and input SHA-256 and section counts, **never prints text** (sentinel absent from stdout, stderr and logs), never enables `set -x`; `show` and `export --sha256` print counts and hashes only.
- [X] T010 Implement `scripts/master_cv.py` (`python -m scripts.master_cv import - | show | export --sha256`), launched as a module, locations from `core/paths.py`. Makes T009 green.
- [X] T011 [P] Write `docs/master-cv.md`: what moves where; **never copy the master file to verva (A2)**; the exact PO command, run from the Mac, piping the file over ssh: `ssh verva 'cd /opt/job-agent && docker compose exec -T api python -m scripts.master_cv import -' < ~/AI-Suite/.cv_pipeline/cv_data_master.json`; the exact backup command to run first (same mechanism as `scripts/deploy.sh`, so the script's "backup younger than 1 hour" check has a documented way to pass): `ssh verva 'cd /opt/job-agent && docker cp scripts/backup_db.py job-tracker:/tmp/backup_db.py && docker exec job-tracker python /tmp/backup_db.py --db /app/data/jobs.db --checkpoints /app/data/cv_agent_checkpoints.sqlite --backup-dir /app/data/backups --ref pre-master-import'`; the switch `CV_MASTER_SOURCE`, drift errors, rollback (unset the switch), and what the sidecar is.
- [X] T012 Rehearse the import on **staging only** (build from the latest prod backup, set LinkedIn off first, then from the Mac `ssh verva 'cd /opt/job-agent && ./scripts/staging.sh run python -m scripts.master_cv import -' < ~/AI-Suite/.cv_pipeline/cv_data_master.json`; the file is never copied to verva (A2)): report counts, hashes, per-rule report, PASS. Nothing printed from the master. **STOP**: show the PO the report (no text in it).

**Checkpoint**: pure module, storage and script green; nothing user-visible changed.

## Phase 3: User Story 1 - See the master CV in the app (P1)

**Goal**: the API serves the master; the Master CV overview shows it section by section. **Independent test**: the screen counts equal the source (6 roles + 3 optional, 7 competencies).

- [X] T013 [US1] Write the read part of `tests/test_api_master_cv.py` (RED): 404 before the import; `GET /v1/me/master-cv` shape (version, author, summary, `export_sha256`, content v2); versions list newest first without content; `GET versions/{n}` immutable; 403 without `read:me`; user isolation; the guard allow-list test and "no SQL in api" test stay green.
- [X] T014 [US1] Implement `api/schemas.py` models and `api/routers/master_cv.py` read routes under `/v1/me`, wire in `api/main.py`, extend the allow-list in `tests/test_api_guard.py`. Makes T013 green.
- [X] T015 [US1] Regenerate `api/openapi.json` (deliberately, `json.dumps(indent=2)`, `info.version="SNAPSHOT"`) and `web/src/lib/api-types.d.ts` (`cd web && npm run generate:api && npm run typecheck`) in one commit; `tests/test_api_openapi.py` and the `web` workflow's `check:api` green.
- [X] T016 [US1] [P] Write web component tests (RED) for `web/src/features/master-cv/` overview matching board `S052-MasterCV`: version line, History link, title and profile, competencies count, roles Always/Optional with bullets Always/If relevant (US1 scenario 2), education, languages, interests, notes collapsed, contact profile read-only. (rebuilt as a summary index after the T025 review X1-X3)
- [X] T017 [US1] Implement the overview screen and routes under `web/src/features/master-cv/` (More > Master CV), read-only, using the generated types. Makes T016 green.

## Phase 4: User Story 4 - The agent reads the master from the same source (P1)

**Goal**: one source for app and agent; parity with the file; version pinned per run. **Independent test**: a CV from the migrated master equals one from the file (SC-001).

- [X] T018 [US4] Write agent tests (RED): `AgentClient.get_master_cv(version=None)`; `load_master()` in `file` mode returns exactly what it returns today; in `api` mode returns `to_legacy(content)` and `select_cv` selection is identical for file master vs api master (SC-001); with the LLM stubbed the rendered `cv_data_<slug>.json` is byte-identical in both modes; the run fetches once, stores `master_version` in the graph state, tailor/review/lint nodes use the pinned snapshot and a `--resume` fetches that exact version (R5); `set_application` sends `master_version`; **S2**: no sidecar and equal hash writes the sidecar and continues, no sidecar and different hash stops with "the file changed since the migration"; with a sidecar, a hand-edited file stops the run and writes nothing; `file` mode with a newer API version prints one warning and continues; empty or invalid master stops with a clear error (edge case); the agent token needs `read:me` only (S7).
- [X] T019 [US4] Implement in `core/cv_agent/api_client.py` (`get_master_cv`), `core/cv_agent/renderer.py` (`load_master()` source switch keyed by `CV_MASTER_SOURCE`, default `file`; atomic export to `CV_PIPELINE_DIR/cv_data_master.json` plus sidecar `cv_data_master.json.version` with version and sha256), `core/cv_agent/nodes.py` and `state.py` (one fetch per run, pinned version), `core/cv_agent/cli.py` only if needed for the application write. Return shape of `load_master()` unchanged; `select.py` and `lint.py` untouched. Makes T018 green.
- [X] T020 [US4] Staging run (Claude, staging only; `JOB_AGENT_API_URL` staging, `CV_OUTPUT_DIR=/tmp/cv_staging_outputs`, `CV_AGENT_CHECKPOINT_DB` scratch, `CV_PUBLISH=off`): the same known posting (FELFEL/Lausanne) with `CV_MASTER_SOURCE=file` then `api`: identical selection and rendered data; drift stop on a hand-edited export; application row shows `master_version`. Report hashes and counts only.

**Checkpoint**: US1 and US4 deliver the read side end to end; editing not yet available.

## Phase 5: User Story 2 - Edit a role and its bullets (P1)

**Goal**: save a new version with conflict safety and plain-words validation. **Independent test**: edit one bullet, the next agent run selects the new wording and an earlier CV is unchanged.

- [X] T021 [US2] Extend `tests/test_api_master_cv.py` (RED): `PUT` 200 returns the new version with author `app` (API writes are `app`; `cli` is only the script, S7); **order of checks** identical content → 200 no new row even with stale `based_on`, then stale → 409 with `current_version`, then 422 with `{path, message}` and no echo (S4); 403 without `write:me`; no new token scope or token is created by this spec (S7); **sentinel test**: a save containing `SENTINEL-052` leaves it out of `caplog`, of the 422 body and of the summary; the log line carries only token id, user id, route, version, status; application `PUT` accepts and returns `master_version` and omitting it never nulls it (S5); summary of an edited bullet names counts, not text.
- [X] T022 [US2] Implement `PUT /v1/me/master-cv` (loose body validated by `core.master_cv.validate`, `log_write(resource_id=<version>)`), the additive `master_version` on `ApplicationUpdate` and `Application` in `api/schemas.py` and `api/routers/me.py`; allow-list entries. Makes T021 green; regenerate OpenAPI and web types in the same commit (as T015).
- [X] T023 [US2] [P] Write web tests (RED) for the role editor (board `MasterCV-Role`): edit, add, mark "If relevant", toggle role use "In every CV"/"Only if relevant", rename keeps bullets; editing visible only when `web_actions_enabled`; save sends `based_on`; field errors in plain words with the red border as on the original `S052-Edit-Text` board (B1: the em dash error is back); **S6**: after a 409 the edited text stays visible and copyable under the conflict banner and "Reload latest version" asks for confirmation before discarding.
- [X] T024 [US2] Implement the role editor and the shared save/conflict component in `web/src/features/master-cv/`. Makes T023 green.
- [ ] T025 [US2] **STOP, UX check**: show the PO the role editor on staging at phone width (light and dark) against the approved boards; time a bullet fix (target under 1 minute, SC-004).

## Phase 6: User Story 3 - Edit the other sections (P2)

**Goal**: title and profile, competencies (max 10), education, languages, interests and the notes for the agent, same rules.

- [X] T026 [US3] [P] Write web tests (RED) for the text editor (title and profile, and the notes for the agent, collapsed by default; board `S052-Edit-Text`) and the list editor (drag to reorder, edit, add; competencies capped at 10 with the message; education Always/If relevant; languages; interests; board `S052-Edit-List`), including the validation messages for em dash, spaced dash, dates and the conflict banner (S6).
- [X] T027 [US3] Implement the text and list editors in `web/src/features/master-cv/`; stable ids are filled by the server, never by the client. Makes T026 green. (API needs no change: `PUT` is whole-document.)

## Phase 7: User Story 5 - Version history (P2)

**Goal**: list of versions with date, source and one-line summary; restore marked "later".

- [X] T028 [US5] [P] Write the web test (RED) for the history screen (board `S052-History`): date, source (App / CLI / Migration), summary line, newest first, restore shown as "later" and disabled. The API list route is already covered by T013.
- [X] T029 [US5] Implement the history screen. Makes T028 green.
- [X] T030 [US5] Accessibility audit of all new screens (light/dark, mobile/desktop): zero failing audits (SC-005); `cd web && npm run lint && npm run typecheck && npm test` green.

## Phase 8: Polish and release

- [ ] T031 `ruff check .`, `python -m pytest tests/`, `web` checks green; `git diff main -- core/cv_agent/lint.py core/cv_agent/select.py` is empty; update `docs/master-cv.md` and `docs/roadmap-api.md` status line; push the branch from a green checkout and wait for **CI green on the exact SHA** (`tests` and `web` workflows).
- [ ] T032 **STOP: post-implementation evals gate** (evals agent: acceptance criteria, definition of done, security of logs and 422 bodies). Fix findings; re-run T031.
- [ ] T033 Staging on the exact SHA (`scripts/staging.sh up <full-sha>`), built from the latest prod backup, `scraper.linkedin.enabled=false` set before any probe: run quickstart 1-6 (import rehearsal, agent parity both modes, a save conflict from a second tab, app edit propagating to the next CV, drift stop). Tear down. Report.
- [ ] T034 **STOP: merge approval** (PO). Show SHA, CI, staging report, and the phase to release (the whole spec, or read side first).
- [ ] T035 After approval: `git merge --ff-only <full-sha>` onto `main` (refuse non-ff); the PO pushes if `ci_gate` blocks; **take a prod DB backup** (schema change); show the deploy plan and **STOP for the PO's go**; then `./scripts/deploy.sh` on verva (order stays backup → stop writers → migrate → **schema-drift audit** → switch; **the audit result goes in the deploy report**, A1); verify `git -C /opt/job-agent rev-parse HEAD` equals the merged SHA, `tailscale serve status` lists `tcp 8501` and `https 8443 /api`, `/health`, the new routes return 404 "No master CV" (read-only check), `scraper.linkedin.enabled` unchanged.
- [ ] T036 **STOP: the PO runs the prod import himself (S1)**, from the Mac, after the documented backup command (A2): `ssh verva 'cd /opt/job-agent && docker compose exec -T api python -m scripts.master_cv import -' < ~/AI-Suite/.cv_pipeline/cv_data_master.json`. The file is never copied to verva. Claude then verifies read-only (`show`: version 1, counts, hashes equal to the file) and never writes the live DB.
- [ ] T037 The PO sets `CV_MASTER_SOURCE=api` for one real application (S2 sidecar path), checks the CV and its `master_version`; then decides the default flip (OP8, PO action). Report: nightly run OK, tracker smoke (feed, status change, job detail), parity script green, FELFEL/Lausanne green (SC-006).
- [ ] T038 Hand over to the PO: release report, rollback line (unset `CV_MASTER_SOURCE`; the read routes are harmless), and remaining follow-ups (restore of an old version, contact details, lint sidecar editing, all out of scope here).

## Dependencies and order

```text
T001 → T002 → (T003 ∥ T004) → T005 → T006 → T007 → (T008 ∥ T009→T010 ∥ T011) → T012 STOP
Foundational → US1 (T013-T017) → US4 (T018-T020) → US2 (T021-T025 STOP) → US3 (T026-T027) → US5 (T028-T030) → release (T031-T038)
```

- US4 needs only the read API (T014) and the import (T012); it can run before the web screens. US2's web part needs US1's screens. US3 and US5 are independent of each other after US2's shared save component (T024).
- Parallel: T003/T004, T008/T011, T016 with T018, T023 with T026/T028 (different files).

## Coverage

| Requirement | Tasks |
|---|---|
| FR-001 single source | T007, T014, T019 |
| FR-002 immutable versions | T006, T007 |
| FR-003 no silent overwrite | T006, T021, T022, T023 |
| FR-004 stable ids, rename keeps bullets | T003, T005, T023 |
| FR-005 validation (em dash, spaced dash, dates incl. Present, max 10) | T004, T005, T021, T026 |
| FR-006 version on application | T006, T007, T018, T019, T022 |
| FR-007 scopes, tailnet, no content in logs | T013, T021, T022 |
| FR-008 migration with parity | T003, T009, T010, T012, T036 |
| FR-009 file export and switch | T018, T019, T037 |
| FR-010 screens behind `web_actions_enabled` | T016, T017, T023, T024, T026, T027 |
| FR-011 history list | T013, T028, T029 |
| SC-001 parity | T018, T020, T033 |
| SC-002 edit reaches next CV | T020, T033 |
| SC-003 no overwrite under concurrency | T006 |
| SC-004 under 1 minute | T025 |
| SC-005 accessibility | T030 |
| SC-006 nightly, smoke, parity, FELFEL | T037 |
| S1-S7 | S1: T009, T010, T012, T036; S2: T018; S3: T004, T009; S4: T006, T021; S5: T006, T021; S6: T023, T026; S7: T021 |

## Implementation strategy

MVP = Phase 2 + US1 + US4 (read side, agent parity, nothing editable yet): shippable and reversible by itself (switch defaults to `file`). Then US2 (editing), then US3 and US5. Each phase leaves the app operational (Constitution XI).
