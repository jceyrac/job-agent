# Data model: Application workspace (054)

Expand-only (Constitution XI). All rows are user space (Constitution X): keyed by `user_id`, never on `jobs`. Added to the `SCHEMA` string in `core/storage.py` plus an idempotent `_migrate_*`; the 049 drift audit treats them as drift until the new image's storage init has run (the deploy order fixed in `f27d602` handles it).

## application_runs

One preparation run (one checkpoint thread). Text columns hold only the PO's own directions and plain-word errors, never document text.

| Column | Type | Notes |
|---|---|---|
| `id` | TEXT PK | uuid4 hex |
| `user_id` | TEXT NOT NULL | owner |
| `job_id` | TEXT NOT NULL | |
| `thread_id` | TEXT NOT NULL | `app-<id>`; checkpointer key (research R3) |
| `status` | TEXT NOT NULL | `queued` · `running` · `needs_you` · `awaiting_approval` · `ready` · `failed` · `stopped` |
| `step` | TEXT | `started` · `analysing` · `writing` · `rendering` · `approval`; display only |
| `directions` | TEXT | PO's optional directions, max 2000 chars |
| `gate_kind` | TEXT | `fix` (analysis) · `approval` · NULL |
| `gate_seq` | INTEGER NOT NULL DEFAULT 0 | bumped each time a gate opens; a decision must carry it (409 if stale) |
| `gate_fields` | TEXT | JSON list of field names the PO must fill, e.g. `["company","contact_profile"]`; names only |
| `decision` | TEXT | JSON: the PO's answer to the open gate (his own fix values, approve, or revision notes), stored when he decides and read by the next segment; cleared when the next gate opens (added at T021: params carry only `run_id`, so the answer needs a home) |
| `error` | TEXT | plain words, no document text |
| `task_id` | TEXT | the current segment's task |
| `master_version` | INTEGER | pinned master version of the run (spec 052) |
| `created_at`, `updated_at`, `finished_at` | TEXT | ISO UTC |

Indexes: `UNIQUE (user_id, job_id) WHERE status IN ('queued','running','needs_you','awaiting_approval')` (FR-001: one active preparation per job, race-safe under `BEGIN IMMEDIATE`); `(user_id, job_id, created_at DESC)`.

State machine (all transitions in storage methods, one transaction each):

```
queued → running → needs_you → queued (fix) → running → awaiting_approval
                                           ↘ stopped
running → awaiting_approval → queued (revise) → running → awaiting_approval
                            → queued (approve) → running → ready
running → failed → queued (retry)
needs_you | awaiting_approval | failed → stopped (Stop; job stays queued)
```

`ready` and `stopped` are terminal. `failed` is terminal until Retry. A stale heartbeat on the runner shows `queued` runs as "CV service not running" (derived, not stored).

## application_versions

Immutable once written, except the single `approved` flag (set once, never cleared; a later revision creates a new version).

| Column | Type | Notes |
|---|---|---|
| `user_id`, `job_id` | TEXT NOT NULL | |
| `version` | INTEGER NOT NULL | 1, 2, … per (user, job) |
| `run_id` | TEXT NOT NULL | |
| `trigger` | TEXT NOT NULL | `first` · `revision` |
| `notes` | TEXT | the PO's revision notes (his own text), NULL for `first` |
| `master_version` | INTEGER | |
| `identity_version` | INTEGER | CV identity version used for this render (recorded like `master_version`; evals A4) |
| `page_count` | INTEGER NOT NULL DEFAULT 0 | number of page images (R6) |
| `rel_dir` | TEXT NOT NULL | relative directory under the data volume, `cv_versions/<user>/<job>/v<N>` |
| `pdf_sha256`, `docx_sha256` | TEXT NOT NULL | |
| `pdf_size`, `docx_size` | INTEGER NOT NULL | bytes |
| `lint_failed` | TEXT | JSON list of check ids |
| `critique_unresolved` | INTEGER NOT NULL DEFAULT 0 | |
| `summary` | TEXT NOT NULL | JSON "What changed" (below) |
| `approved` | INTEGER NOT NULL DEFAULT 0 | |
| `created_at` | TEXT NOT NULL | |

PK `(user_id, job_id, version)`. Index `UNIQUE (user_id, job_id) WHERE approved = 1` (FR-005: exactly one approved).

`summary` JSON (built by the runner from `review.json`, which carries no identity, contact block or photo; user-space document data, never logged):
`{"master_version": n, "roles": [{"title", "kept": bool, "bullets_kept": n, "bullets_total": n}], "competencies": [{"label","kept"}], "education": [{"title","kept"}], "optional_added": [...], "written": {"title", "profile"}, "contact_profile": "swiss|french", "not_claimed": [...], "fit": {"recap","angle","gaps"}, "revision_diff": [{"path","before","after"}]}`. Field names are stable so the web test can use a synthetic fixture.

## job_applications (existing)

Adds `approved_version INTEGER` (nullable, expand-only; NULL before 054). `master_version` already exists (spec 052) and is never nulled by other writes (052 S5 stays true).

## tasks (existing)

Types `cv_prepare` and `cv_resume` join `TASK_TYPES`; params `{"run_id": "..."}` only; timeout 20 min. `claim_next_task(types=None)` gains an optional filter (default = all types, unchanged behaviour for existing tests); the worker passes the non-`cv_*` set, the runner the `cv_*` set. A `cv_worker_heartbeat` key sits next to the worker heartbeat.

## Files on the data volume (not in the DB)

| Path | Owner | Notes |
|---|---|---|
| `cv_outputs/<Company - Title>/…` | agent render | working dir, overwritten per pass (as today) |
| `cv_versions/<user>/<job>/v<N>/` | runner | immutable copy of `.pdf`, `.docx`, `review.json`; hashes in the row |
| `cv_versions/<user>/<job>/v<N>/pages/p-<n>.png` | runner (`pdftoppm`, 2×) | page images, rebuildable from the PDF, excluded from backup |
| `cv_outputs/<Company - Title>/photo.png` | renderer | the photo written from the DB for one render; same protection as the CV files |
| `cv_agent_checkpoints.sqlite` | agent | LangGraph checkpointer (already covered by `backup_db.py --checkpoints`) |

## Config

`cv_prepare_enabled` (config key, default off), surfaced in `GET /v1/me`.

## cv_identity (new, user space; PO decision 2026-12-16)

The CV owner's contact details and photo. One current row per user, versioned by replacement of the row plus a history table is **not** kept (the rendered files are the record); `version` only identifies what a render used.

| Column | Type | Notes |
|---|---|---|
| `user_id` | TEXT PK | owner |
| `version` | INTEGER NOT NULL | starts at 1, +1 on every import |
| `content` | TEXT NOT NULL | canonical JSON: `{"full_name", "email", "links": {"linkedin", "site", "github"}, "contacts": {"swiss": {"location", "note", "phone"}, "french": {"location", "note", "phone"}}}` |
| `photo` | BLOB | PNG bytes, max 1 MB, NULL allowed (the renderer then fails loudly if the master declares a photo) |
| `photo_sha256` | TEXT | |
| `content_sha256` | TEXT NOT NULL | |
| `author` | TEXT NOT NULL | `migration` (the import script) |
| `created_at`, `updated_at` | TEXT NOT NULL | |

Written only by `scripts/cv_identity.py` (module run in the api container, stdin, backup-gated like the master import, prints ids, sizes, hashes, PASS/FAIL, never the values). Read by `GET /v1/me/cv-identity[/photo]` (`read:me`). Validation: required keys, both profiles present, phone and email shape, photo is a PNG within the size cap. Values never appear in logs, errors or test output. No web editor in 054.
