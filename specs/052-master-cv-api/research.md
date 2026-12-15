# Research: Master CV behind the API (spec 052)

Checked against `main` @ `e1f26cf` (worktree `052-master-cv-api`), 2026-12-14. No master text appears in this file: only counts, sizes and key names.

## R1. Does `core/cv_agent/lint.py` reject em dashes in master content? (PO question)

**Yes, indirectly, and the failure cannot be repaired by the agent.**

- `lint.py::_check_em_dash(rendered_data)` fails on any U+2014 in the fields `_iter_text` yields: title, profile, competencies (label and text), role title/dates/sub/bullets, education.
- The rendered data is built by `select_cv` from the master **verbatim** (spec 036b), and only `title` and `profile` are LLM text (`nodes.py::tailor_cv`). So an em dash saved in a master bullet, competency or education line reaches the rendered CV unchanged and fails `em_dash`.
- `em_dash` is in `RETRYABLE_LINT_IDS`. A retry only regenerates title/profile (`tailor_cv` revision mode), so it cannot fix master text: the run burns its revision budget and then fails. This is the exact trap the spec's clarification warns about.
- Today there is no regression: the real master holds **0** em dashes (counted, not printed). The risk starts the day FR-005 stops rejecting them on save.
- Same shape of trap, other rule: `_check_spaced_dash` fails a spaced hyphen or en dash (` - `, ` – `) in profile, competencies and bullets, and is retryable. The real master has **0** such cases in those fields (23 in role titles/subs/dates, where the rule allows them, e.g. date ranges).
- `roles_match_master`, `verbatim_from_master`, `facts_numbers` compare the render with the master: no issue as long as select, review and lint all read **the same master version** (see R5).

**Decision (PO, after the cto review B1, 2026-12-14): refuse on save, lint unchanged.**

- The PO's CV rule removes em dashes from all CV prose, and the agent copies master lines verbatim. Exempting master strings in the lint (the first proposal) would print an em dash in every CV that uses the line, with no warning. So **the em dash check is applied on save** (FR-005) and **`lint.py` is not touched**: the master stays clean at the source and the lint keeps guarding the LLM text.
- Consequence: a saved master can never trip `em_dash` or `spaced_dash`, because save validation applies the same two rules to the same fields (`validate` mirrors `_iter_text`/`_iter_claim_text`: title, profile, competencies label+text, role title/dates/sub/bullets, education; spaced dash on profile, competencies and bullets only, as the lint does). En dashes in date ranges stay valid.
- The first-draft exemption of exact master strings in `_check_em_dash`, and its test, are **dropped**.
- Tests: save refused for an em dash in each checked field and for a spaced dash in profile/competencies/bullets; a master that passes `validate` produces a rendered CV that passes `_check_em_dash` and `_check_spaced_dash` (cross-check test importing the lint checks, so the two rule sets cannot drift).
- Import: the legacy master is checked in **import mode** (S3): the per-rule failure counts are reported, never blocking (today's master reports 0).

## R2. Where the master lives and who reads it

- The file is `CV_PIPELINE_DIR/cv_data_master.json`, default `../.cv_pipeline` next to the repo (`core/paths.py`). **On verva it does not exist**: no `.cv_pipeline` under `/opt`, `$HOME` or the repo parent, and `CV_PIPELINE_DIR` is unset in the worker container. The CV agent runs **on the Mac** and reaches prod only through the API (`core/cv_agent/api_client.py`, `JOB_AGENT_API_URL`; a boundary test forbids `core.storage` imports in the agent).
- So the spec's assumption "the agent container can read it" is moot: the single source must be served by the API, and the migration source file is on the Mac. Verva needs no file.
- Readers of the file today: `renderer.py::load_master()` (called by `tailor_cv`, `review` and `lint` nodes, three times per run; `MASTER_CV_PATH`), the `_load_lint_allowlist` sidecar next to it (untouched, out of scope) and **`.cv_pipeline/render_cv.js`**, which reads `cv_data_master.json` from its own directory as a fallback for `interests` only. So the exported file must keep existing next to the harness on the Mac (FR-009), and its content must stay in the **legacy shape** (see R4).
- Writers: none in the app; the PO edits by hand.

## R3. Storage: database table vs versioned files

**Decision: two user-space tables in SQLite, append-only versions.**

- Constitution X (user space keyed by `user_id`), VII (tailnet, least privilege), and every other user document (`job_applications`) already live in the DB behind `JobStorage`. The API is the single writer; no SQL in `api/`.
- Concurrency (FR-003, SC-003): `BEGIN IMMEDIATE`, compare `based_on` with `MAX(version)`, insert, commit: the same pattern as the other read-then-write transactions in `core/storage.py`. Files would need locks and have no atomic compare-and-swap across the Mac and verva.
- Size: the master is ~10.6 KB of JSON. A full snapshot per version is trivial and makes versions immutable and restorable later without replaying diffs.
- Alternatives: versioned files on verva (rejected: no file location, no atomic CAS, a second persistence mechanism); one row with a JSON history array (rejected: rewrites history on every save, breaks immutability).

## R4. Stable ids and the legacy shape

- The legacy shape is the file shape: `roles`/`optional_roles` of `{title, dates, sub, bullets}`, `optional_bullets` keyed **by role title** (5 keys, all matching a role title today), competencies and education as `[label, text]` pairs, languages and interests as pairs, plus `_note`, `contact`, `relocation`, `filename`, `photo`, `title`, `profile`.
- **Decision:** the stored content (v2) adds an `id` to every role, optional role, bullet, competency, education entry, language and interest, and moves optional bullets under their role (`bullets: [{id, text, use: "always"|"if_relevant"}]`). A pure function `to_legacy(content)` regenerates the exact legacy shape (same key order, `optional_bullets` rebuilt by role title, `use` flags mapped back to `bullets` vs `optional_bullets`). `from_legacy(file_json)` is its inverse used once by the migration.
- Why keep `to_legacy`: `select_cv`, `lint`, the prompt anchor and the harness keep consuming the shape they know. **Zero change to selection or lint logic** (CLAUDE.md "move code verbatim"); this is what makes the SC-001 parity test meaningful.
- Ids: 8 hex chars. The migration derives them deterministically from `(kind, position, text)` so the import is idempotent and testable; new items get random ids on save (the server fills missing ids; clients never invent them). A role rename changes `title` only; its bullets stay attached by construction (FR-004, US2 scenario 3).
- Round trip rule (FR-008): `to_legacy(from_legacy(x)) == x` for the real master, compared as parsed JSON **and** as bytes after canonical dump (`indent=2`, `ensure_ascii=False`, original key order); if the hand file is not canonical, the check is on parsed JSON plus a stored SHA-256 of the canonical export.

## R5. Version pinning (FR-006, edge case "CV in preparation while the master changes")

- Today three nodes call `load_master()` independently; a save mid-run would make select, review and lint disagree (`verbatim_from_master` would fail).
- **Decision:** the run fetches the master **once**, records `master_version` in the graph state, and every later read (including a `--resume` days later from the checkpointer) calls `GET /v1/me/master-cv/versions/{n}`. Versions are immutable, so this is exact. The version is written to `job_applications.master_version` (nullable, expand) via the existing application write, and to the run's `review.json`.
- Existing applications keep `NULL` ("before versioning"); nothing is back-filled.

## R6. The switch and drift (FR-009)

- The agent runs on the Mac, so the natural no-redeploy switch is an **agent env var** `CV_MASTER_SOURCE=file|api` (default `file` until parity is proven on prod, then flipped to `api`). Rollback is unsetting it. A platform `config` key would also work but forces a new field on `GET /v1/me`; the API read endpoint itself is always on (additive, harmless).
- `api` mode: fetch, then write the export atomically to `CV_PIPELINE_DIR/cv_data_master.json` with a sidecar `cv_data_master.json.version` recording `{version, sha256}`. **First switch, no sidecar (S2):** if `cv_data_master.json.version` is missing, compare the file's SHA-256 with the API's current `export_sha256`: equal → write the sidecar and continue; different → stop with "the file changed since the migration". Afterwards, if the file on disk has a hash different from the sidecar (a hand edit since the last export) the agent **stops with a clear error** instead of choosing silently (spec edge case); the PO then saves the file's content through the CLI/app or deletes the sidecar.
- `file` mode: read the file as today; if the API is reachable and its current export hash differs from the file's, print a one-line warning (never fail: file mode is the fallback).

## R7. Validation (FR-005)

- One pure module `core/master_cv.py::validate(content) -> list[{path, message}]`, shared by the API and the CLI. Rules mirror the lint where a failure would be unrepairable: required fields (title, profile, roles' title/dates/sub), date range `[Mon ]YYYY – [Mon ]YYYY` or `[Mon ]YYYY – Present` with an en dash, month optional (PO, OP6 and the T012 decision; the shape of all 9 real dates is the first form; the lint itself has **no** date-format rule, it only compares `dates` verbatim, so this is a new save-time rule from FR-005), at least one role, interests non-empty (lint `interests_present`), competencies ≤ 10, banned phrases from `lint_config.BANNED_PHRASES`, em dash on every field the lint checks, `spaced_dash` on profile/competencies/bullets. **Em dash and spaced dash are refused** (R1). Errors are `{path, message}` in plain words; the response never echoes the submitted text.
- FastAPI's default 422 body echoes `input`. The write endpoint therefore takes a loose `dict` body and validates in the pure module, so no master text is returned in error bodies or end up in exception logs.

## R8. No master content in logs (FR-007, Constitution VII)

- `api/write_log.py::log_write` already logs only token id, user id, route, a `resource_id` and status. The master write passes the **version number** as `resource_id`. The response and the history never log content. Test: a save with a sentinel string, then assert the sentinel is absent from `caplog` and from the 422 body of a failed save. The CLI prints sizes, counts, versions and hashes only.

## R9. Web

- `web/` is React + Vite + TypeScript (`web/src/features/...`); `web_actions_enabled` already comes from `GET /v1/me`. The approved boards (`S052-MasterCV`, `S052-Edit-Text`, `S052-Edit-List`, `S052-History`, `MasterCV-Role`) map to five screens. Editing is hidden unless `web_actions_enabled`.
- **CI lesson from 051:** `api/openapi.json` and `web/src/lib/api-types.d.ts` must be regenerated in the same commit (`npm run generate:api`), or the `web` workflow fails.

## R10. Out-of-scope confirmations

- Contact details (address, phone): not in the master, shown read-only as the `contact` profile code.
- The lint sidecar (`_load_lint_allowlist`) stays a file next to the export. Restore of an old version: later. LLM suggestions: later.
