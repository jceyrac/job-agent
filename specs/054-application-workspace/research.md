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

- **Security.** No new exposure: no port, no network listener. LLM egress to the declared provider only, as the worker today. The runner's *subprocess* gets a scrubbed environment (allow-list: LLM settings, `CV_*`, the agent token, `JOB_AGENT_API_URL`) instead of the whole `.env`. LibreOffice converts a `.docx` that our own harness just generated from JSON, never an uploaded file. Personal data stays out of git by mounting the harness directory from the host (R2). Residual risk: LibreOffice and Node run next to the DB volume (the worker already does too). Hardening deferred: a separate volume plus an API claim protocol (multi-user concern, not now).
- **Cost.** Image grows (estimate +0.5 to 0.8 GB, **to be measured in the first spike**); one more container; DeepSeek cost per run is the same as the Mac's. Build time rises on every deploy (layers cache; the Node/LO layer changes rarely).
- **Failure modes.** LibreOffice hang or profile lock: per-run `-env:UserInstallation`, hard timeout, kill, "Rendering failed, Retry". Out of memory: not a concern at 13 GB free, one run at a time. Service down or image broken: tasks stay queued; the app shows "The CV service is not running" from a heartbeat, like the worker. The API, tracker and scoring are unaffected (separate container). Photo or harness missing: the run **fails at start** with a plain message (new fail-loud check, R2), never a photo-less CV. Master missing: fails at start (spec edge case).
- **Availability.** 24/7, which is the point: Prepare from the phone while the Mac sleeps.
- **CLI parity (FR-003).** The checkpointer then lives on verva. The Mac CLI cannot see it. A run started in the app is answered from the CLI with `ssh verva 'docker compose exec cv-runner python -m core.cv_agent.cli --resume <thread> …'`. FR-003 must say that (open point OP9).

### Option B: the Mac picks up queued tasks

A launchd poller on the Mac claims `cv_*` tasks through the API, runs the existing CLI machinery, uploads the PDF/DOCX.

- **Security.** The Mac needs a token with claim and upload rights (new scope and new endpoints: claim, heartbeat, complete, file upload). Files travel through the API (size limits, hash check). No new code runs on verva. The harness and photo stay where they are today.
- **Cost.** No image change, no deploy risk on verva. But a new consumer protocol (lease, heartbeat, expiry, double-claim guard) and a file-upload endpoint have to be built and tested, which is more new surface than Option A.
- **Failure modes.** Mac asleep, offline, off the tailnet or lid closed: the run sits "queued" for hours. This is the normal state of a laptop. The app must show "Waiting for your Mac" and time out. Two consumers (a second machine, a stale poller) can race a claim. Upload failure mid-render leaves a run without files.
- **Availability.** Only while the Mac is awake. Prepare "from the phone" then often does nothing until the PO opens the laptop, which defeats the spec's purpose ("without the Mac terminal").
- **CLI parity.** Free (checkpointer stays on the Mac).

### Recommendation

**Option A.** Fewer new moving parts (no claim/upload protocol), always available, and every dependency it needs already exists on verva (LLM key, Nextcloud credentials, volume, API). Its real costs are the image size, the provisioning of the harness and photo (R2) and the CLI-parity wording. Keep the driver API-only (as the agent already is), so Option B stays possible later as a fallback without redesign.

First task of the implementation is a **spike** that decides GO/NO-GO for A: build the image target, render a synthetic CV (fixture, no personal data) in the container, compare fonts (Carlito) and page count with the Mac output, record the image size and build time.

## R2. The harness, the photo and the public repo

- Decision: the harness stays **out of git**. It is provisioned by the PO into a host directory (`/opt/cv-pipeline`, bind-mounted read-write at `CV_PIPELINE_DIR` because api-mode `_export` writes `cv_data_master.json` there and `render_cv.js` reads it for the interests fallback). The image installs only `docx` (no personal data) and sets `NODE_PATH`.
- Photo: the master's `photo` is the Mac absolute path. New `CV_PHOTO_PATH` (env) overrides it in the runner; the renderer **fails loudly** if a photo is declared and the file is missing (today it silently drops it). Same for a missing `render_cv.js`.
- Alternatives rejected: committing the harness (public repo, personal data); splitting the harness into a generic public part plus a private contact file (cleaner long term, but a refactor of working code with no user-visible gain now; revisit for multi-user); storing the photo in the DB (overkill).
- CI uses a **stub harness fixture** (a tiny `render_cv.js` that writes placeholder files) so tests never need the real one.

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
- PDF viewing on a phone: an `<iframe>` or `<object>` PDF is unreliable on iOS Safari (typically page 1 only). Recommendation (OP4): **pdf.js bundled** (`pdfjs-dist`, lazy-loaded chunk, same-origin worker, no third-party runtime resource), pages rendered to canvas in a scroll. This is a new dependency and needs the spec's justification (CLAUDE.md). Fallback if the PO refuses the dependency: server-side page images (`pdftoppm`), at the cost that "what is shown" is not the PDF bytes.
- Backup: versions are the record of what was sent. `backup_db.py` already copies the checkpointer; the deploy backup must also include `cv_outputs/` and `cv_versions/` (task in tasks.md).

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
