# cto review — 050 plan (`05081eb`), 2026-12-07: **CHANGES REQUESTED**

Good shape: additive fields, `description` untouched, deterministic split, no new dependency, "In short" reuses the existing `summary`. Four blocking points, the first one changes the value of the whole feature.

Note on the mockup: the PO approved `S050-Job-quickread` in a canvas comment on 2026-12-07; `mockups/README.md` is correct as written.

## Blocking

**K1 — LinkedIn and Indeed are not flat at the source.** The plan puts them in "JobSpy flattens → flat-text split". But `jobspy.scrape_jobs` has `description_format='markdown'` by default (checked in our `.venv`), and our LinkedIn adapter already sets `linkedin_fetch_description=True`. So JobSpy hands us Markdown and our pipeline flattens it afterwards. This matters most: LinkedIn + Indeed are ~65 % of the `new` jobs (local DB: 564 of ~840). Find where the flattening happens and keep JobSpy's Markdown as `description_md`. The flat-text split then only covers the few sources that truly have no structure, and existing jobs.

**K2 — The ingestion path is the API.** With `ingest_via_api` on, scrapers POST to `/v1/ingest/batch`; they don't write `jobs` directly. The plan only mentions `core/scrape.py`. Add the field to the ingest payload schema (`description_md`, optional, `extra="forbid"` models), the ingest endpoint, and the regenerated `openapi.json`. Test both paths (API on and off).

**K3 — Compute sections and key facts on read; store only `description_md`.** The vocabulary is editable without a deploy, so stored `sections`/`key_facts` would go stale on every vocabulary change and need re-processing. The splitter is pure and sub-millisecond. Compute both in the API when a job is read (`GET /v1/me/jobs/{id}`), from `description_md` or else `description`. Benefits: every existing job gets the best-effort split immediately (no backfill job at all), and a vocabulary fix applies everywhere at once. Drop the `sections` and `key_facts` columns.

**K4 — The new column vs the 049 drift guard.** Adding `description_md` to `SCHEMA` makes the live `jobs` table "drifted" until the column exists, and the deploy runs the audit *before* the containers (and `_init_db`) start. Make sure the deploy's migration step adds missing **nullable columns** with `ALTER TABLE ADD COLUMN` (never a rebuild of `jobs`), then the audit passes. Test: a DB without the column → migrate adds it → audit exits 0, `jobs` row count and data unchanged.

## Should fix

- **K5 — Sanitize the HTML→Markdown conversion** (Principle VII: content from third-party sites). Drop `script`/`style`/`iframe`/forms, keep only `http(s)`/`mailto` links, no raw HTML passthrough (keep `react-markdown` without `rehype-raw`). Test with a hostile fixture.
- **K6 — API contract.** `JobDetailResponse` gains `sections` and `key_facts` (typed models, not `Any`); regenerate the web types; the guard test that `web/` holds no business rule still applies (the web renders what the API returns, in the approved order).
- **K7 — Key-fact patterns.** Salary: CHF/EUR/GBP/USD, ranges, "k", per year/month/day, FR/DE formats ("CHF 120'000", "120.000 €"). Show nothing rather than a wrong value; fixtures per language. Precision on 50 sampled jobs reviewed by the PO, like the split.
- **K8 — Coverage baseline in the plan.** Report, on the current catalogue, the share of `new` jobs per source category, and after K1 how many have `description_md`. That's the baseline for the coverage target you deferred to plan time.

**Next:** fix K1–K4 in research/plan/data-model (K1 with evidence: where the flattening happens), add K5–K8, then `/speckit-tasks`.
