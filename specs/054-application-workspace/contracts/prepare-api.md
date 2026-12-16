# Contract: Prepare and Application workspace API (054)

Base `/v1/me`, tailnet only, user-scoped (`get_user_db`). New models in `api/schemas.py`; OpenAPI snapshot and `web/src/api-types.d.ts` regenerated in the same commit. No SQL in `api/` (storage methods only); no LLM and no long work in a handler (the handlers enqueue tasks).

Scopes: reads `read:me`; `prepare`, `decision`, `stop` need `write:me` **and** `tasks:run` (they enqueue a task; same pair as `score_job`). The web identity already has both. The agent token is unchanged (the driver writes nothing to the DB; research R5).

Error envelope: `{"error": "...", "message": "..."}`. Error bodies never echo directions, notes or document text.

## POST /jobs/{job_id}/prepare

Body `{"directions": "optional text, max 2000"}`. Starts a run, enqueues `cv_prepare`.

- `202` new run `{run: Run}`.
- `200` an active run exists: `{run: Run, already_running: true}` (no second run; spec US1.2).
- `409 prepare_disabled` when `cv_prepare_enabled` is off; `409 no_master` when no master CV version exists, `409 no_identity` when no CV identity exists (plain words); `404` unknown job; `422` directions too long.
- Pre-flight: a blank title or company creates the run directly in `needs_you` with `gate_fields` set, no task and no LLM call.
- A job in `new` is moved to `queued` through the existing transition (R1 behaviour).

## GET /jobs/{job_id}/preparation

`200 {run: Run | null, versions: [Version], approved_version: int | null, service: "ok" | "down"}`. `run` is the latest run. `service` derives from the runner heartbeat. `Version` has no summary here (list stays small).

## GET /jobs/{job_id}/versions/{n}

`200 Version` with the full `summary` ("What changed"), lint and critique flags, `page_count`. `404` if not the owner's.

## GET /jobs/{job_id}/versions/{n}/file/{kind}

`kind` in `pdf | docx`. Streams the stored file; `Content-Disposition` uses the `application_folder_name` convention; `Cache-Control: private, no-store`. The `ETag` is the stored sha256 (SC-002). `404` when the version or file is missing. No path component comes from the request.

## GET /jobs/{job_id}/versions/{n}/pages/{p}

`p` from 1 to `page_count`. `200 image/png`, the cached page image of that version (rendered by the runner, never in the handler). `Cache-Control: private, max-age=31536000, immutable` is **not** used: `private, no-store`, like the files. `404` for a missing version or page or another owner's.

## GET /cv-identity and GET /cv-identity/photo

For the agent (and later a web editor). `GET /cv-identity` → `200 {version, content, content_sha256, photo_sha256}`; `GET /cv-identity/photo` → `200 image/png`. Scope `read:me`. `404 {error:"not_found", message:"No CV identity"}` before the import (the photo route is 404 when there is no photo). Values are never logged; errors never echo them. No write route in 054 (the script writes).

## POST /jobs/{job_id}/preparation/decision

Body (one of):

- `{"gate_seq": n, "kind": "fix", "company"?, "title"?, "contact_profile"?: "swiss"|"french"}` → resumes after a needs-you stop (`cv_resume`). Missing required fields → `422` listing field names.
- `{"gate_seq": n, "kind": "approve", "version": v}` → marks the run for approval of version `v` (must be the latest), enqueues `cv_resume`; the version is flagged approved only after `file_and_record` succeeded and the job is `ready`.
- `{"gate_seq": n, "kind": "revise", "notes": "one change per line"}` → notes required, max 4000 chars; enqueues `cv_resume`; a new version follows.
- `{"gate_seq": n, "kind": "stop"}` → run `stopped`; running task cancelled via the existing cancel path; the job stays `queued`.

Responses: `200 {run: Run}`; `409 already_decided` with the current `{run}` when `gate_seq` is stale or the run is not at a gate (two-device case); `404`.

## POST /jobs/{job_id}/preparation/retry

For a `failed` run: re-enqueues the segment (`cv_resume` with no decision; the graph continues from the last checkpoint). `409` if the run is not `failed`.

## Existing endpoints extended (additive)

- Applications list rows gain `preparation: {status, step, needs_you: bool} | null` (drives the "Needs you" badge and sort: Needs you first, then Preparing, then Ready).
- `GET /me` gains `cv_prepare_enabled: bool`.

## Models

```
Run {id, job_id, status, step, directions?, gate: {kind, seq, fields[]} | null,
     error?, master_version?, created_at, updated_at}
Version {version, trigger, notes?, master_version, identity_version, created_at, approved,
         lint_failed[], critique_unresolved, pdf_size, docx_size, pdf_sha256, page_count}
VersionDetail = Version + {summary}   # see data-model.md
```

## Runner control protocol (internal, not HTTP)

Driver stdout, one JSON per line after the marker `CV_EVENT `; allowed keys: `type` (`step` | `needs_you` | `version` | `approval` | `done` | `error`), `step`, `fields` (names), `dir`, `message` (plain words, never document text). Everything else the driver prints is a progress line already used today (`cv_agent: …`). A test asserts no other key appears and that sentinel text never does.
