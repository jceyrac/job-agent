# Research: Application workspace (054)

All facts below were read from the code on `main` (f27d602) or measured read-only on verva on 2026-12-15. Nothing about the master CV or any document text is quoted; only names, sizes and flags.

## R1. Where the CV agent and the renderer run (the key decision)

### What the code and prod look like today

| Fact | Source |
|---|---|
| The agent reads and writes only through the API (`AgentClient`, scoped bearer). It does not import `core.storage` (boundary test). So it can run on any host that reaches the API. | `core/cv_agent/api_client.py`, `tests/test_cv_agent_boundary.py` |
| Rendering = `node render_cv.js` (docx library) then LibreOffice headless to PDF. Both are subprocesses of `renderer.render_documents`. | `core/cv_agent/renderer.py` |
| The harness lives **outside the repo** in `~/AI-Suite/.cv_pipeline` (`render_cv.js`, 158 lines, `docx ^9.7.1`, 10 MB of `node_modules`). `render_cv.js` hard-codes the PO's email, LinkedIn, site, GitHub and **two phone numbers**. | `CV_PIPELINE_DIR` in `core/paths.py`; file read for names only |
| **The GitHub repo is public** (`gh repo view`: `isPrivate=false`). The harness therefore cannot be committed as is. | measured |
| The master's `photo` field is an **absolute path on the Mac** (231 KB PNG). `render_cv.js` silently skips the photo when the file does not exist. In a container the CV would be produced **without the photo**, with no error. | `render_cv.js` line 55; checked: absolute, exists on the Mac |
| Fonts: the harness asks for Calibri; the Mac's PDFs embed **Carlito** (metric-compatible substitute). Linux has the same substitute (`fonts-crosextra-carlito`). | `pdffonts`-equivalent on an existing PDF |
| Prod containers: **no Node, no LibreOffice**. verva host: neither, and no `.cv_pipeline`. Image today is `python:3.11-slim` + web `dist`. | `docker exec job-worker which node soffice` |
| The prod `.env` already carries `CV_NC_USER/BASE_URL/APP_PASSWORD` (Nextcloud publish) and the LLM settings (scoring runs on the worker). | variable **names** only |
| No `cv_agent_checkpoints.sqlite` exists on prod: the agent has only ever run on the Mac. `backup_db.py` already takes a `--checkpoints` path. | `ls /app/data` |
| verva: 4 vCPU, 15.8 GB RAM (13 GB available), 532 GB free disk. | `free`, `df` |
| The worker is a single consumer that claims **any** queued task and holds the **pipeline lock** (shared with the nightly cron, ~40 min) for the whole task. `claim_next_task()` has no type filter. | `core/worker.py`, `core/storage.py:1938` |
| A graph run is not one process: gates use `interrupt()`; the checkpointer (`SqliteSaver`) holds state; resume = a new `invoke(Command(resume=…))`. | `graph.py`, `cli.py` |

### Option A: run in a container on verva (recommended)

A new compose service `cv-runner`: same repo, an image target that adds Node (`docx` installed at build), LibreOffice Writer (no GUI, no recommends) and Carlito. It runs a worker variant restricted to the new task types, so it never queues behind a 60-minute scrape and never takes the pipeline lock.

- **Security.** No new exposure: no port, no network listener. LLM egress to the declared provider only, as the worker today. The runner's *subprocess* gets a scrubbed environment (allow-list: LLM settings, `CV_*`, the agent token, `JOB_AGENT_API_URL`) instead of the whole `.env`. LibreOffice converts a `.docx` that our own harness just generated from JSON, never an uploaded file. Personal data is in the database, not on disk or in git (R2, PO 2026-12-16); the harness in the image is generic. Residual risk: LibreOffice and Node run next to the DB volume (the worker already does too). Hardening deferred: a separate volume plus an API claim protocol (multi-user concern, not now).
- **Cost.** Image grows (estimate +0.5 to 0.8 GB, **to be measured in the first spike**); one more container; DeepSeek cost per run is the same as the Mac's. Build time rises on every deploy (layers cache; the Node/LO layer changes rarely).
- **Failure modes.** LibreOffice hang or profile lock: per-run `-env:UserInstallation`, hard timeout, kill, "Rendering failed, Retry". Out of memory: not a concern at 13 GB free, one run at a time. Service down or image broken: tasks stay queued; the app shows "The CV service is not running" from a heartbeat, like the worker. The API, tracker and scoring are unaffected (separate container). CV identity (contact details or photo) missing: the run **fails at start** with a plain message (new fail-loud check, R2), never a photo-less CV. Master missing: fails at start (spec edge case).
- **Availability.** 24/7, which is the point: Prepare from the phone while the Mac sleeps.
- **CLI parity (FR-003).** The checkpointer then lives on verva. The Mac CLI cannot see it. A run started in the app is answered from the CLI with `ssh verva 'docker compose exec cv-runner python -m core.cv_agent.cli --resume <thread> …'`. FR-003 is amended accordingly (PO, 2026-12-16, OP9 decided A).

### Option B: the Mac picks up queued tasks

A launchd poller on the Mac claims `cv_*` tasks through the API, runs the existing CLI machinery, uploads the PDF/DOCX.

- **Security.** The Mac needs a token with claim and upload rights (new scope and new endpoints: claim, heartbeat, complete, file upload). Files travel through the API (size limits, hash check). No new code runs on verva. The harness and photo stay where they are today.
- **Cost.** No image change, no deploy risk on verva. But a new consumer protocol (lease, heartbeat, expiry, double-claim guard) and a file-upload endpoint have to be built and tested, which is more new surface than Option A.
- **Failure modes.** Mac asleep, offline, off the tailnet or lid closed: the run sits "queued" for hours. This is the normal state of a laptop. The app must show "Waiting for your Mac" and time out. Two consumers (a second machine, a stale poller) can race a claim. Upload failure mid-render leaves a run without files.
- **Availability.** Only while the Mac is awake. Prepare "from the phone" then often does nothing until the PO opens the laptop, which defeats the spec's purpose ("without the Mac terminal").
- **CLI parity.** Free (checkpointer stays on the Mac).

### Recommendation

**Option A.** Fewer new moving parts (no claim/upload protocol), always available, and every dependency it needs already exists on verva (LLM key, Nextcloud credentials, volume, API). Its real costs are the image size, the one-time CV identity import (R2) and the CLI-parity wording. Keep the driver API-only (as the agent already is), so Option B stays possible later as a fallback without redesign.

First task of the implementation is a **spike** that decides GO/NO-GO for A: build the image target, render a synthetic CV (fixture, no personal data) in the container, compare fonts (Carlito) and page count with the Mac output, record the image size and build time.

## R2. Personal data in the database; a generic, committed harness (PO decision 2026-12-16, replaces the host mount)

The repo is public and the PO keeps it public. The earlier plan kept the harness and photo out of git on a host mount. The PO decided instead: **personal data goes to the database; the harness becomes generic and is committed.** No personal data lives on disk outside the database and the data volume.

- **New user-space record `cv_identity`** (data-model.md): full name, email, links (LinkedIn, site, GitHub), the **Swiss and French contact blocks** (location, note, phone) and the **photo** (PNG blob with sha256). Versioned (`version`, bumped on each import), one current row per user. Not folded into the master CV: the master is append-only with a byte-exact legacy export and a canonical hash (spec 052), and a 230 KB photo would be copied into every version.
- **Served by the API like the master** (spec 052): `GET /v1/me/cv-identity` (JSON) and `GET /v1/me/cv-identity/photo` (PNG), scope `read:me`. The agent token already has it. Written by a script run inside the api container, `python -m scripts.cv_identity import -` (stdin), run **by the PO** from the Mac with a pack built locally (`pack` subcommand: identity JSON plus the photo file, base64, no printing). Agents never write prod. No web editor in 054 (out of scope).
- **The harness is generic and committed** under `render/` (`render_cv.js`, `package.json`): the hard-coded name, email, links and contact blocks are replaced by `D.identity` and `D.contact_block` from the data file; it fails with a plain message when they are missing. It no longer reads `cv_data_master.json` (the renderer already falls back to the master for `interests`; the harness keeps the "interests must not be empty" check on the data it is given).
- **Renderer** (`core/cv_agent/renderer.py`, agent boundary kept: API only): fetches the identity (one GET per run, pinned version recorded), writes the photo to the per-application work dir, sets `data["identity"]`, `data["contact_block"]` (chosen by `proposed_profile`) and `data["photo"]` (that file), still sets `contact` `CH|FR` (the lint's `contact_consistency` reads it), and **fails loudly** if the identity or the photo is missing. The master's own `photo` field (a Mac path) is ignored. `lint.py` is untouched; extra data keys are ignored by the checks (a test proves it).
- **Mac CLI continuity (evals A2)**: the renderer falls back to the legacy behaviour only when `HARNESS_DIR` explicitly points at the legacy harness (documented rollback). Otherwise, with no identity on the API, the CLI stops at start with "Import your CV identity" and writes nothing. After the deploy the order is: Mac parity check, identity import, then any Mac CLI or app run.
- **Output files** carry the contact details (they are the CV; the data json is published today too) and live on the data volume. `review.json` and the version summary strip `identity`, `contact_block` and `photo` (the bundle already strips `photo`).
- **Harness location vs master export**: new `HARNESS_DIR` (default `<repo>/render`, read-only in the container) is separate from `CV_PIPELINE_DIR` (where api mode exports the legacy master file and its sidecar). In the runner `CV_PIPELINE_DIR` points to a writable directory on the data volume, so the container root filesystem can be read-only (C1). On the Mac, the CLI switches to the committed harness (`HARNESS_DIR`); **a parity check on the PO's Mac** renders the same data with the old and the new harness and compares the `document.xml` hashes (PASS/FAIL only) before the old harness is retired.
- **Guard test** (kept, per the PO): scans tracked code and fixtures for personal strings. It cannot contain the strings themselves (the repo is public), so it uses patterns (phone numbers, email addresses outside an allow-list, a `.cv_pipeline` path, an absolute home path in `render/`, `core/cv_agent/`, `tests/fixtures/`), plus an optional **gitignored local file** of literal strings that the PO keeps on his Mac and CI skips when absent. Existing public mentions (for example a scraper User-Agent) are explicitly allow-listed, not hidden.
- Alternatives rejected: identity inside the master CV (versioning cost, parity risk, binary in canonical JSON); photo as a file on the volume (the PO asked for the database); host mount (replaced).
- CI uses a stub fixture for the generic harness output where the real `docx` library is not needed, and one real render of a **synthetic** identity in the spike and in a CI job if cheap.

## R3. Task model: segments, not one long task

The worker holds the lock and a worker slot for the whole task. A run that waits at a gate for days cannot be a task. So:

- `cv_prepare` runs the graph from the start to the **next stop** (a needs-you stop, the approval gate, failure or completion) and exits 0. State lives in the checkpointer.
- `cv_resume` runs one more segment after a decision (fix, revise, approve).
- A run is a row in `application_runs` (R5). Tasks carry only `{run_id}` as params (no text), so `idx_tasks_active_dedup` cannot be defeated by differing directions.
- Per-job exclusivity: a partial unique index on active runs, taken under `BEGIN IMMEDIATE`.
- `claim_next_task()` gets a `types` filter. The existing worker claims only non-`cv_*` types; the runner only `cv_*` (otherwise the old worker would try `command_for("cv_prepare")` and fail it).
- Segment timeout: 20 min (5 to 6 LLM calls plus a render are minutes). On timeout or crash the run shows Failed with Retry; Retry re-invokes the graph from the last checkpoint (`invoke(None, config)`).
- Thread id per run, `app-<run_id>`, not the job id: a Stopped run leaves an abandoned checkpoint, and a later Prepare on the same job must not resume it. The CLI already takes any thread id for `--resume`.

## R4. Gate 1 answered automatically (the second question)

Inputs at the gate (payload of `analysis_gate`): `score`, `fit_analysis`, `proposed_profile`, `contact_profile_source`, `contact_profile_flag` (`mixed_locations` | `unknown_country` | none; the profile is then `french`), `job_title`, `job_company`.

Rule, one pure function `core/cv_agent/app_gate.py::decide_analysis(payload, directions, fixes)` used by the app driver and unit-tested; no LLM:

| Condition at the gate | Result |
|---|---|
| title and company non-blank **and** `contact_profile_flag` empty | auto-answer `{"decision":"proceed","user_directives":<directions>,"title_override":""}`; the run continues to the CV without stopping |
| title blank or company blank | **stop, needs you**, fields: the blank one(s) |
| `contact_profile_flag` set | **stop, needs you**, field: contact profile (Swiss or French) |
| both | one stop with all fields |
| `score` is `None` (111 tracked jobs are unscored) | **not a stop**: the agent reads the score read-only and the gate payload tolerates `None` |

Resume after a stop: `{"decision":"proceed","user_directives":<same directions>,"company"?,"title"?,"proposed_profile"?}`; `analysis_gate` already accepts exactly these keys and clears the flag when a profile is given.

Rules that follow:

- **Stop in the app never sends `abort`.** `abort` routes to `mark_skipped`, which **archives the job** (CLI meaning). The spec says Stop leaves the job in To prepare, so the app marks the run `stopped` and does not resume the graph.
- **Pre-flight**: title and company are known from the DB when Prepare is pressed, so a blank one stops the run before any LLM call. The contact flag only exists after `resolve_reference`, so that stop happens at the gate, after the two analysis LLM calls (cents; accepted, OP8).
- The analysis payload (fit recap, angle, gaps) is still saved on the run for the What-changed tab. It is never logged.
- Approval gate: answered only by the PO (approve, or revise with notes). Lint failure and unresolved critique are shown next to Approve; approving stays possible (spec US3.4).
- Two devices: each gate has a `gate_seq`; a decision carries it; a stale one gets 409 "Already decided" plus the new state.
- Parity (SC-003): the CLI's `prompt_analysis_gate` builds the same decision dict from keyboard input; a test feeds both paths the same inputs with the LLM stubbed and compares the resume dicts and the final state.

## R5. Where the state lives

Two new user-space tables (data-model.md): `application_runs` and `application_versions`, plus `job_applications.approved_version`. All keyed by `user_id` (Constitution X). Expand-only.

- The driver (inside the agent boundary) writes nothing to the DB. It prints **control lines** (`CV_EVENT {json}`: step, stop reason with field names, version ready with a directory) to stdout. The runner process (new `core/cv_runner.py`, allowed to use `JobStorage`) persists them. This avoids new runner scopes and write endpoints. Control lines never carry document text.
- "What changed" content comes from the existing `review.json` (selection, fit analysis, lint, critique, `revision_diff`, uncovered gaps), read from the data volume by the runner and stored as a structured JSON summary on the version. That summary is user-space document data: stored, never logged.

## R6. Files, versions, downloads

- The renderer overwrites the same filenames on every pass, so each version is **copied** to an immutable directory `cv_versions/<user>/<job>/v<N>/` with sha256 and size recorded. Nextcloud publish stays as today (spec 029); the byte-identity check (SC-002) compares the version's sha256 with the published file.
- The API streams the files from the data volume (the api container already mounts it). The path is built from DB ids, never from request text; ownership is checked; `Cache-Control: private, no-store`; the name follows `application_folder_name` (spec US4).
- PDF viewing on a phone (PO decision 2026-12-16, OP4 = B): **page images rendered on the server**. The runner runs `pdftoppm` (poppler-utils in the `cv` image) right after a version is stored: one PNG per page at 2×, written under `cv_versions/<user>/<job>/v<N>/pages/` with `page_count` on the version. Cached by construction (immutable per version); never rendered inside an HTTP handler. The API serves `…/versions/{n}/pages/{p}` as `image/png`; the web shows them in a scroll. No new web dependency and nothing parses a PDF in the browser. It is still the PDF, page by page; **Download returns the exact PDF** (sha256 equal to the stored and published file). Text is not selectable in the preview (accepted).
- Backup and retention (C5): versions are the record of what was sent. `backup_db.py` already copies the checkpointer; the deploy backup must also include `cv_outputs/` and `cv_versions/` (task with a test). The checkpointer holds CV and job-ad text: same protection as the DB, never in logs. Retention: versions and page images are kept indefinitely (a few applications a month); the page cache is rebuildable from the PDF and excluded from the backup.

## R7. Leak surfaces to close (SC-004)

- `tasks.error` stores the **last 20 output lines** of a failed task and `task_events` store every line. The driver must therefore print only control lines and a class name plus a plain message on failure, never a traceback that could carry document text. A sentinel test (as in 052) runs the driver with a sentinel string in the master, the job description and the directions and asserts it appears in no task event, no task error, no log record and no API error body.
- `review.json` and the CV files live on the volume only; the API serves them by id.

## R8. Dependencies on earlier specs

- 052: the master must be **imported on prod by the PO** and the runner forces `CV_MASTER_SOURCE=api` (a run on `file` has no file on verva). The runner's pin and drift guard are the 052 ones.
- 051/LinkedIn: no relation.
- Existing statuses: Prepare moves `new` to `queued` when needed (existing transition graph); approve moves `queued` to `ready` through `file_and_record`'s existing `set_status`.

## R9. Rollback and flags (Constitution XI)

- Server flag `cv_prepare_enabled` (config key, surfaced in `GET /v1/me` like `web_actions_enabled`): off, the Prepare button is hidden and `POST …/prepare` answers 409. Stopping the `cv-runner` container leaves tasks queued and harmless.
- The CLI path is untouched and remains the fallback.

## R10. Hardening the `cv-runner` container (cto C1, C2)

- **Amended by the PO after the spike (2026-12-16)**: the volume is root-owned, so the runner runs as **root** with `cap_drop: [ALL]`, `no-new-privileges`, a read-only root filesystem, tmpfs and a memory limit (no volume ownership change on prod). Compose keys tested by a file test: `read_only: true`, `tmpfs` for `/tmp` and the LibreOffice profile (`-env:UserInstallation` points into it), `cap_drop: [ALL]`, `security_opt: no-new-privileges`, `mem_limit`, no published ports, no `network_mode: host`. Writable paths: the data volume only.
- Subprocess environment allow-list (explicit, in code): the LLM settings, `CV_*`, `JOB_AGENT_API_URL`, `JOB_AGENT_API_TOKEN`, plus the minimum the interpreter needs (`PATH`, `HOME`, `LANG`, `NODE_PATH`). A test runs the driver with a fake `.env` and environment holding a sentinel secret and asserts the subprocess cannot see it. The runner process itself may read `.env` (it already does as a worker).
- The agent token for the runner is the existing scoped one (`read:me`, `write:me`, `tasks:run`, `ingest` as today for the agent); no new scope.

## R11. Spike pass criteria (cto C3, written before running it)

Run on a **synthetic** identity, photo and CV fixture (no personal data), once in the `cv` container and once on the Mac with the same generic harness. (Criterion 4 was restated by the PO after the first run as a structural check; see `spike-criteria.md`. The container render is the reference; LibreOffice is pinned in the `cv` target.)

1. **Page count** equal to the Mac render of the same fixture.
2. **Carlito embedded** in the PDF, no fallback font (checked from the PDF font table).
3. **Photo present** in the docx and visible in page 1 of the PDF.
4. **Visual diff of page 1** between container and Mac under an agreed threshold: at most 1.0 % of pixels differ at 150 dpi (to be confirmed or changed by the PO before the run).
5. **Image size** of the `cv` target within OP12 (at most about 1 GB over the current image) and the build time recorded.

A miss on any is **NO-GO** and Option B is re-planned. The result is reported with numbers only and the task list stops there for the PO.

## R12. Runner prerequisite guard (cto C7)

The runner forces `CV_MASTER_SOURCE=api`. If no master version exists it fails at start with "Import or fix your master CV" (the prod master is already planned as version 1, so this is a guard, not a blocker). The same guard applies to a missing CV identity ("Import your CV identity").

## R13. Deploy order (cto C6)

New tables are declared in `SCHEMA` plus idempotent `_migrate_*`, so the drift audit passes after the new image's storage init (deploy order of `f27d602`: backup, rebuild, stop writers, storage init, drift audit, switch). Staging is built from the newest prod backup with LinkedIn off before any probe. `deploy.sh` must also build and start `cv-runner` and stop it with the writers.
