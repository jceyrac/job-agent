# Research — Structured job sections (050)

## D1 — Keep JobSpy's Markdown; stop flattening it (K1)

- **Decision**: LinkedIn and Indeed are **not flat at the source** — JobSpy returns Markdown by default, and we flatten it ourselves. Keep JobSpy's Markdown as `description_md`; the flat-text split is then only a fallback for existing jobs (and any source that genuinely has no structure).
- **Evidence**: `.venv/lib/python3.11/site-packages/jobspy/__init__.py:44` defaults `description_format: str = "markdown"` (also `jobspy/model.py:317` `DescriptionFormat.MARKDOWN`); `core/scrapers/boards/linkedin.py:67` sets `linkedin_fetch_description=True`. The flattening is in `core/scrapers/boards/_jobspy_helpers.py` `dataframe_to_postings` (lines 53–59): it strips HTML tags then **strips the Markdown markers** (`re.sub(r"[#*`>\[\]]+", " ", …)`) and collapses whitespace — so the Markdown JobSpy produced is destroyed here.
- **Rationale**: LinkedIn + Indeed are ~68 % of `new` jobs (see D8); keeping their structure is most of the value.
- **Alternatives considered**: keep flattening and best-effort split flat text — rejected (we already have the structure and are throwing it away).

## D2 — Ingestion writes `description_md` through the API path (K2)

- **Decision**: with `ingest_via_api` on, scrapers POST to `POST /v1/ingest/batch`; the ingest payload schema gains an optional `description_md` field (pydantic `extra="forbid"`), the ingest endpoint + `JobStorage.ingest_batch` carry it to the new `jobs.description_md` column, and `openapi.json` is regenerated. The direct (non-API) path writes the same field. Both paths are tested.
- **Rationale**: the API is the single DB writer (spec 045); the field must flow through it, not bypass it.
- **Alternatives considered**: scrapers write `jobs` directly — rejected (violates the ingestion contract).

## D3 — Compute sections and key facts on read; store only `description_md` (K3)

- **Decision**: drop the `sections` and `key_facts` columns. The deterministic splitter and fact extractor run **on read** — in `GET /v1/me/jobs/{id}` — from `description_md` (or `description` when it's absent). Only `description_md` is stored.
- **Rationale**: the heading vocabulary is editable without a deploy, so stored `sections`/`key_facts` would go stale on every vocabulary change. The splitter is pure and sub-millisecond. This also means **every existing job gets the split immediately — no backfill job at all** — and a vocabulary fix applies everywhere at once.
- **Alternatives considered**: store the split — rejected (stale on vocabulary change, needs re-processing); a backfill job — rejected (unnecessary once computed on read).

## D4 — New nullable column vs the 049 drift guard (K4)

- **Decision**: adding `description_md` to `SCHEMA` makes the live `jobs` table "drifted" until the column exists; the deploy runs the audit **before** `_init_db` starts the containers. The deploy's migration step therefore adds missing **nullable** columns with `ALTER TABLE jobs ADD COLUMN description_md TEXT` (never a rebuild of `jobs`) before the audit. `jobs` row count and data are unchanged.
- **Rationale**: Principle XI — a rebuild of `jobs` (FKs, 3 k rows, many readers) is unjustified for one nullable column.
- **Alternatives considered**: rebuild `jobs` — rejected (risk for no benefit).

## D5 — Sanitize the HTML→Markdown conversion (K5)

- **Decision**: the converter drops `script`/`style`/`iframe`/form elements, keeps only `http(s)`/`mailto` links, and passes no raw HTML through — the front keeps `react-markdown` **without** `rehype-raw`. A hostile fixture tests it.
- **Rationale**: Principle VII — the description is third-party content.
- **Alternatives considered**: `rehype-raw` passthrough — rejected (XSS surface).

## D6 — API contract for sections and key facts (K6)

- **Decision**: `JobDetailResponse` gains `sections` and `key_facts` as **typed models** (not `Any`), computed on read; the web types are regenerated. The web renders what the API returns in the approved order and holds no business rule (existing guard test applies).
- **Rationale**: a typed contract keeps the splitter's output shape explicit end-to-end.
- **Alternatives considered**: `Any` passthrough — rejected (silent drift).

## D7 — Key-fact patterns (K7)

- **Decision**: salary patterns cover CHF/EUR/GBP/USD, ranges, "k", per-year/month/day, and FR/DE formats ("CHF 120'000", "120.000 €"). A fact is shown **only when matched with confidence** — never a wrong value. Fixtures per language; precision measured on 50 sampled jobs reviewed by the PO, like the split.
- **Rationale**: a wrong salary erodes trust more than an absent one.
- **Alternatives considered**: regex-per-currency without confidence gating — rejected (false positives).

## D8 — Coverage baseline (K8)

- **Decision**: record the baseline on the current catalogue (prod 2026-12-07): of **2,203 `new` jobs**, Indeed 989 (44.9 %) + LinkedIn 517 (23.5 %) = **1,506 (68.4 %)** come from JobSpy (now Markdown); the remaining **697 (31.6 %)** are HTML sources (HeadHunter 244, free_work 191, Greenhouse 96, WeWorkRemotely 63, Web3Career 40, Jobup 20, CryptoJobsList 16, RemoteOK 13, Lever 9, Workable 3, Gem 1, paste 1). After K1 **~100 %** of new jobs will carry `description_md` (JobSpy native + HTML converted).
- **Rationale**: this is the baseline for the coverage target deferred to plan time (SC-002).
- **Alternatives considered**: none — it's a measurement, not a choice.

## D9 — Summary path (already plumbed)

- **Decision**: reuse the scorer's existing `summary` for "In short": scorer → `jobs.summary` → `GET /v1/me/jobs/{id}` (`JobPrepare.summary`) → `toFeedJob` (`FeedJob.summary`) → job page. Only the render is new.
- **Rationale**: no new LLM call; the prose already exists.
- **Alternatives considered**: a new summary — rejected (redundant).
