# Implementation Plan: Structured job sections

**Branch**: `050-structured-job-sections` | **Date**: 2026-12-07 | **Spec**: `specs/050-structured-job-sections/spec.md`

**Input**: Feature specification from `/specs/050-structured-job-sections/spec.md`

## Summary

The goal: the PO can read a job on the job page and decide (prepare / archive) without opening the original posting. The job page gains, top to bottom: a **key-facts row**, an **"In short"** block (the scorer's existing `summary`, AI-labelled), then the description **split into six collapsible sections** in a fixed reading order with a raw-text fallback. The split and the facts are **deterministic** (EN/FR/DE heading/pattern matching, no LLM) and **computed on read**, not stored. Ingestion stores only a **Markdown description** (`description_md`): JobSpy already produces Markdown (we stop flattening it — K1), and the HTML sources convert their HTML to Markdown via a small sanitized converter. No backfill job is needed — every job gets the split on read.

## Technical Context

**Language/Version**: Python 3.11 (`core/`), TypeScript/React (`web/`), SQLite (WAL).

**Primary Dependencies**: `beautifulsoup4` (already used by scrapers) for a small deterministic HTML→Markdown converter — **no new backend dependency**. Frontend already renders Markdown (`react-markdown`).

**Storage**: `data/jobs.db`. One new nullable column `jobs.description_md` (Markdown). `sections` and `key_facts` are **not stored** — computed on read.

**Testing**: pytest (splitter/fact fixtures EN/FR/DE, determinism, precision gate, hostile sanitizer fixture, K4 migration, ingest-via-API + direct path) + vitest (job-page render) + existing parity/guard tests.

**Target Platform**: verva (Ubuntu, Docker) + tailnet web front.

**Project Type**: monorepo (`core/` domain + `api/` + `web/` front).

**Performance Goals**: the splitter and fact extractor are pure functions — sub-millisecond per job, no model call; computed per read in the API (an in-memory cache can be added later if needed).

**Constraints**: no LLM in the split/fact path (Principle IV); deterministic; `description` field untouched (expand/contract); no backfill job; sanitized third-party HTML (Principle VII).

**Scale/Scope**: 25+ scrapers, ~3,000 jobs; one nullable column; one new deterministic module; one job-page render path.

## Constitution Check

- **IV (deterministic, prose LLM only)** — PASS. Split and facts are heading/pattern matching, never an LLM; the scorer's `summary` is prose already produced at scoring time.
- **II (prose vs code)** — PASS. Heading vocabulary + fact patterns are versioned prose; splitter/extractor are code.
- **V (surgical)** — PASS. One nullable column, one deterministic module, one API read path, one job-page render change.
- **VII (security)** — PASS. HTML→Markdown sanitized (script/style/iframe/forms dropped, http(s)/mailto links only, no `rehype-raw`).
- **X (shared catalogue vs user space)** — PASS. `description_md` is a catalogue fact; the computed sections/facts are user-independent.
- **XI (progressive migration)** — PASS. Nullable column added via `ALTER TABLE ADD COLUMN` (never a `jobs` rebuild), `description` retained as fallback, computed on read so no backfill.

## Project Structure

```text
config/
└── heading_vocabulary.yml   # NEW — versioned EN/FR/DE heading → section mapping (prose, E4)

core/
├── description_sections.py   # NEW — deterministic splitter + key-fact extractor + vocabulary loader (pure, EN/FR/DE)
├── html_to_markdown.py       # NEW — sanitized HTML→Markdown converter (BeautifulSoup)
├── models.py                 # + JobPosting.description_md
├── storage.py                # + jobs.description_md (nullable), ingest_batch carries it
├── scrape.py                 # ingest writes description_md (direct + API paths)
├── scrapers/boards/_jobspy_helpers.py  # stop flattening JobSpy's Markdown (K1)
└── (HTML scrapers pass description_md via the converter)

api/
├── schemas.py                # ingest payload + JobDetailResponse gain description_md / sections / key_facts (typed)
├── routers/me.py             # GET /v1/me/jobs/{id} computes sections + key_facts on read
└── openapi.json              # regenerated

web/src/
├── features/feed/JobPage.tsx # render key facts → "In short" → collapsible sections → raw fallback
└── (design-system components/tokens only)

scripts/
├── deploy.sh                 # migration step: ALTER TABLE ADD COLUMN for nullable description_md before the audit (K4)
├── backfill_description_md.py# NEW — optional small re-fetch for a handful of jobs (US6)
└── section_coverage.py       # NEW — per-source share of new jobs with ≥2 sections (SC-002 baseline)

tests/
├── test_description_sections.py  # NEW — EN/FR/DE fixtures, determinism, precision, fact patterns
├── test_html_to_markdown.py      # NEW — hostile sanitizer fixture (K5)
└── (existing suite unchanged)
```

## Per-source table — Markdown is available everywhere (K1)

| Category | Sources | Markdown at ingestion? |
|---|---|---|
| JobSpy aggregators | `linkedin`, `indeed` | **Yes — native** (JobSpy `description_format='markdown'`); we currently flatten it in `_jobspy_helpers.py` — stop |
| ATS adapters | `greenhouse`, `lever`, `ashby`, `gem`, `workable`, `smartrecruiters`, `recruitee`, `workday` | **Yes** — convert HTML → Markdown |
| Company sites | `sygnum`, `tangem` | **Yes** — convert HTML → Markdown |
| HTML-scraped boards | `web3career`, `cryptojobs_com`, `cryptojobslist`, `defi_jobs`, `tietalent`, `jobup`, `joinup`, `free_work`, `hh_network`, `beincrypto_jobs`, `xing`, `malt`, `jobs_ch` | **Yes** — convert HTML → Markdown |
| API boards | `remoteok`, `weworkremotely` | **Yes** — convert HTML → Markdown |

The flat-text best-effort split is now **only** a fallback for existing jobs whose `description_md` is absent. The exact per-adapter field is verified during implementation.

## New field and computed outputs

- **`jobs.description_md`** (stored, nullable) — Markdown: JobSpy native, or sanitized HTML→Markdown for the rest. `jobs.description` stays plain text (source of truth + fallback).
- **`sections`** and **`key_facts`** — **computed on read** in `GET /v1/me/jobs/{id}` from `description_md` (or `description`), typed in the API response; never stored.

## Config switches (Principle XI rollback)

- **`job_sections_enabled`** — the render switch: off falls back to today's job page, no redeploy (F1).
- **`flat_split_enabled`** — the precision gate for the best-effort flat split; default **off** (show raw text) until the PO measures ≥ 90 % on 50 sampled jobs (E2/FR-008).

## "In short" summary path — already plumbed

scorer `summary` → `jobs.summary` → `GET /v1/me/jobs/{id}` (`JobPrepare.summary`) → `toFeedJob` (`FeedJob.summary`) → job page renders it AI-labelled. Only the render is new.

## Coverage baseline (K8)

On the current catalogue (prod 2026-12-07), **2,203 `new` jobs**: Indeed 989 (44.9 %) + LinkedIn 517 (23.5 %) = **1,506 (68.4 %) JobSpy** (now native Markdown); **697 (31.6 %) HTML sources** (HeadHunter 244, free_work 191, Greenhouse 96, WeWorkRemotely 63, Web3Career 40, Jobup 20, CryptoJobsList 16, RemoteOK 13, Lever 9, Workable 3, Gem 1, paste 1). After K1, **~100 %** of new jobs will carry `description_md` — the baseline for the deferred coverage target (SC-002).

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| A small custom HTML→Markdown converter (vs a lib like `markdownify`) | Avoids a new dependency and gives control over sanitization (K5) | A lib is battle-tested but adds a dependency + a sanitization pass anyway |
| Split/facts computed on read (vs stored) | The vocabulary is editable without deploy; stored values would go stale | Storing them needs a re-processing/backfill job (K3 rejects it) |
