# API (v1, read + write) — loaded when working under api/

- `api/` is a FastAPI app over `core`, tailnet-only, auth with scoped bearer
  tokens (`read:catalogue`, `read:me`, `write:me`, `write:catalogue`,
  `tasks:run`, `tasks:pipeline`, `ingest`) bound to a user. Tokens are managed with
  `python -m scripts.api_token` (SHA-256 hashes only, raw token printed once).
- Endpoints are versioned under `/v1` and grouped one router per domain
  (`api/routers/`: `catalogue`, `me`, `master_cv`, `cv_identity`, `preparation`,
  `tasks`, `ingest`); `/health` is outside `/v1` and unauthenticated. Each payload
  equals its `JobStorage` source field-for-field (pydantic `extra="forbid"`).
- **Writes** are synchronous, scoped, and mirror the tracker's
  `JobStorage` calls:
  - `write:me` — job status + lifecycle events (`PUT /v1/me/jobs/{id}/status`,
    `POST …/events`, `PATCH/DELETE …/events/{event_id}`); company relationship
    (`PATCH /v1/me/companies/{id}`); contacts (`POST/PATCH /v1/me/contacts…`);
    interactions; active-profile switch and profile criteria edit
    (`PUT /v1/me/active-profile`, `PUT /v1/me/profiles/{id}` — no rescoring).
  - `write:catalogue` — shared company facts only (`PATCH /v1/companies/{id}`),
    fact fields (`name, website, company_country, industry_sector, company_size,
    x_handle, careers_url, ats_provider, ats_identifier, scraping_method,
    research_notes`); user-space `notes`/`status`/`monitored` are rejected.
  - Writes are capped at 64 KB (`413`; 5 MB for `POST /v1/ingest/batch`), validated by explicit models
    (`extra="forbid"` → `422`), and emit one structured log line
    (`api/write_log.py` — token id, user id, route, resource id, status; never
    the body or token value).
- **Tasks** — long work is requested, not run, by clients. A `POST
  /v1/me/tasks` (`{type, params}`) validates and enqueues (or returns the
  identical active task) and answers `202`; the `worker` container claims and
  runs it as a module command (`core/tasks.py`). `GET /v1/me/tasks`,
  `GET …/tasks/{id}`, `GET …/tasks/{id}/events` (SSE `Accept:
  text/event-stream` with `Last-Event-ID` resume + JSON fallback) and
  `POST …/tasks/{id}/cancel` complete the surface. Scopes: `extract`/`score`/`score_job`
  need `tasks:run`; `scrape`/`scrape_monitored` need `tasks:run` +
  `tasks:pipeline`; reads need `read:me`. No LLM/subprocess in a handler (guard
  test).
- **No SQL in `api/`** — all DB access goes through `JobStorage`; a guard test
  fails on any non-allow-listed method (read + write set), a `sqlite3` import,
  or an unbound `JobStorage` outside `api/deps.py`'s auth path. One `JobStorage`
  per request (unbound for auth, bound to the token's `user_id` for data). No
  LLM/long work in a handler.
- Scores are user-scoped in `JobStorage` (`get_user_scores_for_job`) — the API
  never calls the cross-user `get_scores_for_job` (spec 039 rule).
- Future public exposure is a deliberate separate step: see `docs/api-exposure.md`.
