# Implementation Plan: Structured job sections

**Branch**: `050-structured-job-sections` | **Date**: 2026-12-07 | **Spec**: `specs/050-structured-job-sections/spec.md`

**Input**: Feature specification from `/specs/050-structured-job-sections/spec.md`

## Summary

The goal: the PO can read a job on the job page and decide (prepare / archive) without opening the original posting. The job page gains, top to bottom: a **key-facts row** (salary, languages, seniority, contract, on-site/remote, start date — only when stated), an **"In short"** block (the scorer's existing `summary`, AI-labelled), then the description **split into six collapsible sections** in a fixed reading order with a raw-text fallback. The split and the facts are **deterministic** (EN/FR/DE heading/pattern matching, no LLM). Ingestion gains a **Markdown description** (new `description_md` field) for sources that still have their HTML; JobSpy sources (LinkedIn/Indeed) keep the flat text and get a best-effort split. Backfill is a small optional aid for a handful of existing jobs, not a catalogue migration.

## Technical Context

**Language/Version**: Python 3.11 (`core/`), TypeScript/React (`web/`), SQLite (WAL).

**Primary Dependencies**: `beautifulsoup4` (already used by scrapers) for a small deterministic HTML→Markdown converter — **no new backend dependency**. Frontend already renders Markdown (`react-markdown`).

**Storage**: `data/jobs.db`. New additive columns on `jobs`: `description_md` (Markdown), `sections` (JSON), `key_facts` (JSON). `description` stays plain text.

**Testing**: pytest (splitter/fact fixtures EN/FR/DE, determinism, precision gate) + vitest (job-page render) + existing parity/guard tests.

**Target Platform**: verva (Ubuntu, Docker) + tailnet web front.

**Project Type**: monorepo (`core/` domain + `api/` + `web/` front).

**Performance Goals**: the splitter and fact extractor are pure functions — per-job, sub-millisecond, no model call; ingestion unchanged in shape (one extra field).

**Constraints**: no LLM anywhere in the split/fact path (Principle IV); deterministic (byte-identical across runs); `description` field untouched (expand/contract); backfill optional and never blocks ingestion (Principle XI).

**Scale/Scope**: 25+ scrapers, ~3,000 jobs; new fields on one table; one new job-page render path.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **IV (deterministic, prose LLM only)** — PASS. The section split and key-fact extraction are heading/pattern matching, never an LLM; the scorer's `summary` is prose and already produced by the LLM at scoring time.
- **II (prose vs code)** — PASS. The heading vocabulary is versioned prose (editable without deploy); the splitter/fact extractor are code.
- **V (surgical)** — PASS. Additive fields on `jobs`, one new deterministic module, one job-page render change; no scraper/orchestration rewrite.
- **X (shared catalogue vs user space)** — PASS. `description_md`/`sections`/`key_facts` are catalogue facts (per job, no user), like the existing extracted fields.
- **XI (progressive migration)** — PASS. Additive columns, raw `description` retained as fallback, backfill optional and non-blocking.

## Project Structure

### Documentation (this feature)

```text
specs/050-structured-job-sections/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
└── tasks.md          # /speckit-tasks (not created here)
```

### Source Code (repository root)

```text
core/
├── description_sections.py   # NEW — deterministic splitter + key-fact extractor (pure)
├── html_to_markdown.py       # NEW — small deterministic HTML→Markdown converter (BeautifulSoup)
├── scrape.py                 # ingestion writes description_md where HTML is available
├── storage.py                # + description_md / sections / key_facts columns (additive)
└── (scrapers keep their HTML where available; JobSpy sources stay flat)

web/src/
├── features/feed/JobPage.tsx # render key facts → "In short" → collapsible sections → raw fallback
└── (design-system components/tokens only)

tests/
├── test_description_sections.py  # NEW — EN/FR/DE fixtures, determinism, precision gate
└── (existing suite unchanged)
```

## Per-source table — who keeps HTML, who gets the flat split

| Category | Sources | HTML at ingestion? |
|---|---|---|
| ATS adapters | `greenhouse`, `lever`, `ashby`, `gem`, `workable`, `smartrecruiters`, `recruitee`, `workday` | **Yes** (API returns HTML/structured content) → convert to Markdown |
| Company sites | `sygnum`, `tangem` | **Yes** (HTML scrape) → Markdown |
| HTML-scraped boards | `web3career`, `cryptojobs_com`, `cryptojobslist`, `defi_jobs`, `tietalent`, `jobup`, `joinup`, `free_work`, `hh_network`, `beincrypto_jobs`, `xing`, `malt`, `jobs_ch` | **Yes** (HTML scrape) → Markdown |
| API boards (HTML description) | `remoteok`, `weworkremotely` | **Yes** (API returns HTML, currently stripped with regex) → Markdown |
| JobSpy aggregators | `linkedin`, `indeed` | **No** (JobSpy flattens) → flat-text best-effort split |

The exact per-adapter field (e.g. Greenhouse `content`, Lever `descriptionBody`) is verified during implementation; the category mapping above is the source of truth for which path each source takes.

## New fields and how the summary reaches the page

- **`jobs.description_md`** — Markdown rendering of the original structure, written at ingestion for the "HTML at ingestion" sources; NULL for JobSpy/flat sources.
- **`jobs.sections`** — JSON `{name: markdown}` of the deterministic split (six sections + `other` + `about_the_role` intro), derived from `description_md` (or the flat `description`).
- **`jobs.key_facts`** — JSON of the deterministic facts (salary, languages, seniority, contract, on-site/remote, start date), only the ones found.
- **`jobs.description`** — unchanged plain text (source of truth + fallback).

**"In short" path (no new plumbing):** the scorer already writes `summary` (2–3 sentences) → stored in `jobs.summary` → returned by `GET /v1/me/jobs/{id}` (`JobPrepare.summary`) → mapped to `FeedJob.summary` by `web/src/lib/api.ts` (`toFeedJob`) → the job page renders it as the AI-labelled "In short" block. Only the render is new.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| A small custom HTML→Markdown converter (vs a lib like `markdownify`) | Avoids a new dependency (constitution: justify every new dep) and the conversion is a bounded, deterministic subset (headings/lists/paragraphs/links/emphasis) | A lib is battle-tested but adds a dependency for a ~100-line deterministic transform |
