# Tasks: Structured job sections

**Input**: Design documents from `/specs/050-structured-job-sections/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, quickstart.md

**Tests**: test-first (E1) — the sanitizer, splitter and fact-extractor tests are written before their implementation and shown failing first.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: parallel (different files, no dependency on incomplete tasks)
- **[Story]**: maps to a spec user story (US1–US6)
- Exact file paths in every description.

## Path Conventions

- `core/html_to_markdown.py` — sanitized HTML→Markdown (new)
- `core/description_sections.py` — deterministic splitter + fact extractor + vocabulary loader (new)
- `config/heading_vocabulary.yml` — versioned EN/FR/DE heading → section mapping (new, prose)
- `core/models.py` / `core/storage.py` — `description_md` field/column
- `core/scrapers/boards/_jobspy_helpers.py` — stop flattening JobSpy Markdown
- `api/schemas.py` / `api/routers/me.py` / `api/openapi.json` — ingest + read contract
- `scripts/deploy.sh` — K4 nullable-column migration
- `web/src/features/feed/JobPage.tsx` — key facts → "In short" → sections
- `tests/test_html_to_markdown.py`, `tests/test_description_sections.py` — the test-first suites (new)

---

## Phase 1: Setup

- [ ] T001 Add `description_md: str | None = None` to `JobPosting` in `core/models.py` (default None, so no scraper change is required to build).

---

## Phase 2: Foundational — test-first (Blocking Prerequisites)

**⚠️ CRITICAL**: tests T002–T004 are written FIRST and must FAIL before T005–T007; no user-story work starts before the converter, splitter, vocabulary and column exist.

### Tests (write FIRST, must FAIL) ⚠️

- [ ] T002 [P] `tests/test_html_to_markdown.py` — hostile fixture: `script`/`style`/`iframe`/forms dropped, `javascript:`/`data:` URLs stripped, `http(s)`/`mailto` kept, no raw HTML passthrough (K5). FAILS: `html_to_markdown` doesn't exist yet.
- [ ] T003 [P] `tests/test_description_sections.py` — EN/FR/DE heading fixtures map to the correct section; intro → `about_the_role`; unrecognized heading → `other`; same input twice is byte-identical (determinism). FAILS: `split_sections` doesn't exist yet.
- [ ] T004 [P] `tests/test_description_sections.py` — key-fact patterns: salary CHF/EUR/GBP/USD ranges, "k", per-year/month/day, FR/DE ("CHF 120'000", "120.000 €"); absent facts never emitted. FAILS: `extract_key_facts` doesn't exist yet.

### Implementation

- [ ] T005 Implement `core/html_to_markdown.py` — deterministic HTML→Markdown over `beautifulsoup4` (headings/lists/paragraphs/links/emphasis), sanitized per K5.
- [ ] T006 Implement `core/description_sections.py` — pure `split_sections(md) -> dict` and `extract_key_facts(md) -> dict` (no LLM, Principle IV; K3/K7).
- [ ] T007 Create `config/heading_vocabulary.yml` (versioned EN/FR/DE heading → section mapping) and a loader in `core/description_sections.py` with a short TTL cache so an edit applies without a deploy; a test reads the file and runs the T003 fixtures against it on every change (E4/FR-009).
- [ ] T008 Add `jobs.description_md TEXT` (nullable) to `SCHEMA` in `core/storage.py`; `ingest_batch` carries it (K2).
- [ ] T009 Add the K4 migration to `scripts/deploy.sh` — `ALTER TABLE jobs ADD COLUMN description_md TEXT` (nullable, never a rebuild) before the schema-drift audit (K4).

---

## Phase 3: User Story 4 — Ingestion keeps the original formatting (Priority: P1)

**Goal**: `description_md` is populated at ingestion — JobSpy's native Markdown kept, HTML sources converted — through both the ingest-via-API and the direct path.

**Independent Test**: ingesting a JobSpy posting yields `description_md` carrying the headings/lists JobSpy produced and a `description` byte-identical to today's output; an HTML posting yields converted Markdown; the plain `description` is unchanged.

- [ ] T010 [US4] In `core/scrapers/boards/_jobspy_helpers.py` `dataframe_to_postings`, stop stripping JobSpy's Markdown: keep the raw description as `description_md`, and keep the flattened `description` **byte-identical to today's output** (K1, lines 53–59). Add a test with a fixture JobSpy dataframe (LinkedIn + Indeed rows) proving both (E3).
- [ ] T011 [US4] In each HTML/ATS scraper that produces `description` from HTML (per the plan's per-source table), also populate `description_md` via `html_to_markdown` (K2 direct path).
- [ ] T012 [US4] Add `description_md` (optional) to the ingest payload model in `api/schemas.py` (`extra="forbid"`), thread it through the ingest endpoint, regenerate `api/openapi.json`, and test both paths — with `description_md`, and without it (still works) — in `tests/` (K2/E3).

**Checkpoint**: ingestion writes `description_md` on both paths; `description` is unchanged.

---

## Phase 4: User Story 5 — The split is deterministic, never an LLM (Priority: P1)

**Goal**: the split is correct and deterministic, and the flat-text best-effort split is gated by a measured precision threshold.

**Independent Test**: EN/FR/DE fixtures split correctly and byte-identically; the flat-text split uses conservative rules and is disabled by default.

- [ ] T013 [US5] Implement the **conservative flat-text rules** in `core/description_sections.py` (heading phrase at sentence/line start, title-case or followed by a list-like run) with a fixture of "requirements in a sentence" false positives that must **not** split (E2).
- [ ] T014 [US5] Add the precision-gate config switch `flat_split_enabled` (default **off**) — jobs without `description_md` show the raw text while it's off (E2/FR-008).

---

## Phase 5: User Story 3 — Sections in reading order (Priority: P1)

**Goal**: the API computes sections on read and the job page renders them in the approved order, with the raw-text fallback and a render switch.

**Independent Test**: a job with headings renders Responsibilities (open) → Requirements (open) → Nice to have → Benefits → About the role → About the company (collapsed) → Other; a job without headings renders its raw description; the switch falls back to today's page.

- [ ] T015 [US3] Add typed `sections` and `key_facts` models to `api/schemas.py` (not `Any`), compute them on read in `GET /v1/me/jobs/{id}` (from `description_md` else `description`), and test the typed response on both sources (K3/K6/E3).
- [ ] T016 [US3] Render the collapsible sections in `web/src/features/feed/JobPage.tsx` (U1/U2/U3 defaults, "Other" block, raw fallback) and add the `job_sections_enabled` config switch to fall back to today's page without a redeploy (F1/Principle XI).

**Checkpoint**: sections render in order; the render switch works; existing jobs get the flat split on read behind the `flat_split_enabled` flag.

---

## Phase 6: User Story 1 — Key facts at a glance (Priority: P1)

**Goal**: the key-facts row surfaces salary/languages/seniority/contract/on-site/start date only when stated.

**Independent Test**: a posting stating a salary and languages shows them; one stating neither shows nothing.

- [ ] T017 [US1] Render the key-facts row in `web/src/features/feed/JobPage.tsx` from the `key_facts` returned by the API, above the summary (design-system components/tokens only, 44 px targets).

---

## Phase 7: User Story 2 — "In short" summary (Priority: P1)

**Goal**: the scorer's existing `summary` renders above the sections, labelled AI-written.

**Independent Test**: a job with a `summary` shows it labelled; one without shows no block.

- [ ] T018 [US2] Render the AI-labelled "In short" block in `web/src/features/feed/JobPage.tsx` from `job.summary` (already plumbed — no new field/LLM).

---

## Phase 8: User Story 6 — A few existing jobs are backfilled for testing (Priority: P3)

**Goal**: an optional, small script re-fetches a chosen handful of jobs to populate `description_md` for validation.

**Independent Test**: running it on a few chosen jobs populates their `description_md`; every other job is untouched.

- [ ] T019 [US6] Implement a small optional re-fetch script (e.g. `scripts/backfill_description_md.py`) that re-fetches a chosen handful of jobs (per the per-source re-fetch list) and writes `description_md`, never blocking ingestion.

---

## Phase 9: Release & coverage

**Purpose**: the coverage target, the precision gate measurement, and the release/DoD steps (E5/E6).

- [ ] T020 [P] Write a read-only coverage script (e.g. `scripts/section_coverage.py`) that reports, per source, the share of `new` jobs with ≥ 2 recognized sections — the baseline for the deferred SC-002 target (E5).
- [ ] T021 [P] Operational: after the ingestion change ships, the PO times 20 recent jobs on the phone (≤ 30 s, ≥ 16/20) and the result is recorded in `specs/050-structured-job-sections/reviews/` (SC-001/E5).
- [ ] T022 [P] Operational: sample 50 flat jobs, show the best-effort split to the PO, record precision in `reviews/`; switch `flat_split_enabled` on only if ≥ 90 % (SC-004/E2).
- [ ] T023 [P] Add a front Vitest for the reading order, open/collapsed defaults and the raw fallback in `web/src/features/feed/` (E6).
- [ ] T024 [P] Run Lighthouse accessibility on the new job page (light/dark, mobile/desktop) — 100, zero failing audits (E6).
- [ ] T025 Staging (with the K4 column step exercised) → PO visual check → prod deploy → DoD (nightly cron, tracker smoke, parity, FELFEL/Lausanne) (E6/Principle XI).

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (T001)** → **Foundational (T002–T009)** → all user stories.
- **US4 (T010–T012)** and **US5 (T013–T014)** depend on Foundational.
- **US3 (T015–T016)** depends on US4 + US5 (the API reads `description_md` and computes sections; the precision gate gates the flat split).
- **US1 (T017) / US2 (T018)** depend on US3.
- **US6 (T019)** depends on US4.
- **Release (T020–T025)** after US1–US3; T021/T022 are operational (PO-timed), T025 is the deploy.

### User Story Dependencies

- **US4** and **US5** are independent of each other after Foundational.
- **US3** depends on US4 + US5.
- **US1 / US2** depend on US3.
- **US6** depends on US4.

### Parallel Opportunities

- T002/T003/T004 (foundational tests) in parallel; T005–T007 after them.
- T010/T012 (US4) and T013/T014 (US5) in parallel after Foundational.
- T020/T021/T022/T023/T024 (release) in parallel.

---

## Implementation Strategy

### MVP First (K1 ingestion + US3 render together — F2)

1. Foundational (T001–T009): converter + splitter + vocabulary + `description_md` + migration.
2. US4 (T010–T012): JobSpy Markdown kept, HTML converted, both paths.
3. US5 (T013–T014): flat-split rules + `flat_split_enabled` gate.
4. US3 (T015–T016): API computes on read + job page renders sections + `job_sections_enabled` switch.
5. **STOP and validate**: a new JobSpy/HTML job renders its Markdown as collapsible sections; an old flat job shows the raw text (flag off).

### Incremental Delivery

1. Foundational → converter + splitter + vocabulary + column.
2. US4 → `description_md` from JobSpy + HTML sources.
3. US5 → deterministic split + precision gate.
4. US3 → sections render (MVP).
5. US1 → key-facts row; US2 → "In short".
6. US6 → optional re-fetch script.
7. Release → coverage baseline, PO timing + precision, Vitest, Lighthouse, deploy + DoD.

---

## Notes

- [P] = different files, no dependency on incomplete tasks.
- The split and facts are **computed on read**, never stored (K3) — no backfill job for sections.
- `description` stays plain text (source of truth + fallback); only `description_md` is added.
- The K4 migration is `ALTER TABLE ADD COLUMN` (nullable), never a rebuild of `jobs`.
- Two config switches: `flat_split_enabled` (precision gate, default off) and `job_sections_enabled` (render switch, Principle XI rollback).
- UI work is gated on the PO's approval of `S050-Job-quickread` (mockups/README.md).
