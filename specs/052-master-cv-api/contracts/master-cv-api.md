# Contract: Master CV API (additive, spec 052)

All routes are under `/v1/me/master-cv`, user-scoped (`user_id` from the token), tailnet only. No SQL in `api/`: new `JobStorage` methods are added to the allow-list in `tests/test_api_guard.py`. `api/openapi.json` and `web/src/lib/api-types.d.ts` regenerate in the same commit.

## Scopes

| Route | Scope |
|---|---|
| `GET /v1/me/master-cv`, `GET .../versions`, `GET .../versions/{n}` | `read:me` |
| `PUT /v1/me/master-cv` | `write:me` |

The identity (web app) has both; the CV agent token needs `read:me` only (it never writes the master). Authors: identity → `app`, token → `cli`; `migration` is set only by the one-time script.

## GET /v1/me/master-cv

200: `{ "version": 3, "created_at": "...", "author": "app", "summary": "...", "export_sha256": "...", "content": MasterCV }` (content = v2 shape, see data-model.md). 404 `{"detail":"No master CV"}` before the migration.

## GET /v1/me/master-cv/versions

200: `{ "items": [ {"version": 3, "created_at": "...", "author": "app", "summary": "...", "size_bytes": 10614} ], "total": 3 }`, newest first. No content.

## GET /v1/me/master-cv/versions/{n}

200: as the current read, for version `n` (immutable; used by the agent to resume a run on its pinned version). 404 if absent.

## PUT /v1/me/master-cv

Body: `{ "based_on": 3, "content": MasterCV, "summary": null }` (loose object, validated by `core.master_cv.validate`; `summary` is ignored, the server computes it).

- 200: the new version (same shape as GET). A save whose content equals the current version returns 200 with the **current** version unchanged (no new row).
- 409: `{ "detail": "master changed elsewhere", "current_version": 4 }`, nothing written (FR-003, SC-003).
- 422: `{ "detail": "invalid master CV", "errors": [ {"path": "roles[1].dates", "message": "..."} ] }`, nothing written; the submitted text is not echoed.
- 403 without `write:me`. The web editing UI is also hidden unless `web_actions_enabled`; the API does not enforce that switch (same as the other `/v1/me` writes).
- Log line (existing `log_write`): `write_ok ... route=PUT /v1/me/master-cv resource_id=<new version> status=200`. No content, no summary text.

## Application write (existing, additive)

`PUT /v1/me/jobs/{job_id}/application` body gains an optional `master_version: int | null`; `GET` responses of `Application` gain `master_version`. Old clients that omit it leave the stored value untouched.

## Agent client (`core/cv_agent/api_client.py`)

New `get_master_cv(version: int | None = None) -> dict` (current or pinned). `renderer.load_master()` keeps its name and return shape (the **legacy** dict) and gains `master_source()`: `file` → read the file as today; `api` → `to_legacy(content)` and refresh the exported file (research R6). The run reads the master once and stores `master_version` in the graph state.

## CLI (`python -m scripts.master_cv`, run in the api container on verva)

`import -` (stdin, the legacy file), `show` (counts, version, hashes only), `export --sha256` (hash only). It prints sizes, counts, versions and hashes, never text.
