# Tasks: Structured job sections

**Input**: Design documents from `/specs/050-structured-job-sections/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, quickstart.md

**Tests**: test-first for the splitter and fact extractor (determinism, precision, sanitizer).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: parallel (different files, no dependency on incomplete tasks)
- **[Story]**: maps to a spec user story (US1–US6)
- Exact file paths in every description.

## Path Conventions

- `core/html_to_markdown.py` — sanitized HTML→Markdown (new)
- `core/description_sections.py` — deterministic splitter + fact extractor (new)
- `core/models.py` / `core/storage.py` — `description_md` field/column
- `core/scrapers/boards/_jobspy_helpers.py` — stop flattening JobSpy Markdown
- `api/schemas.py` / `api/routers/me.py` / `api/openapi.json` — ingest + read contract
- `scripts/deploy.sh` — K4 nullable-column migration
- `web/src/features/feed/JobPage.tsx` — key facts → "In short" → sections
- `tests/test_description_sections.py` — the test-first suite (new)

---

## Phase 1: Setup

- [ ] T001 Add `description_md: str | None = None` to `JobPosting` in `core/models.py` (default None, so no scraper change is required to build).

---

## Phase 2: Foundational (Blocking Prerequisites)

**⚠️ CRITICAL**: no user-story work starts before the splitter, converter and column exist.

- [ ] T002 Implement `core/html_to_markdown.py` — a deterministic HTML→Markdown converter over `beautifulsoup4` that drops `script`/`style`/`iframe`/form, keeps only `http(s)`/`mailto` links, and emits headings/lists/paragraphs/emphasis (K5).
- [ ] T003 Implement `core/description_sections.py` — pure `split_sections(md) -> dict` and `extract_key_facts(md) -> dict` (EN/FR/DE heading + fact patterns; no LLM, Principle IV; K3/K7). Text before the first heading → `about_the_role`; unrecognized headings → `other` in document order.
- [ ] T004 Add `jobs.description_md TEXT` (nullable) to `SCHEMA` in `core/storage.py`, and have `ingest_batch` carry `description_md` into it (K2).
- [ ] T005 Add the K4 migration to `scripts/deploy.sh` — `ALTER TABLE jobs ADD COLUMN description_md TEXT` (nullable, never a rebuild) before the schema-drift audit (K4).

---

## Phase 3: User Story 4 — Ingestion keeps the original formatting (Priority: P1)

**Goal**: `description_md` is populated at ingestion — JobSpy's native Markdown kept, HTML sources converted — through both the ingest-via-API and the direct path.

**Independent Test**: ingesting a JobSpy posting yields `description_md` carrying the headings/lists JobSpy produced; an HTML posting yields converted Markdown; the plain `description` is unchanged.

- [ ] T006 [US4] In `core/scrapers/boards/_jobspy_helpers.py` `dataframe_to_postings`, stop stripping JobSpy's Markdown: keep the raw description as `description_md` (and still emit the flattened `description`) (K1, lines 53–59).
- [ ] T007 [US4] In each HTML/ATS scraper that produces `description` from HTML (per the plan's per-source table), also populate `description_md` via `html_to_markdown` (K2 direct path).
- [ ] T008 [US4] Add `description_md` (optional) to the ingest payload model in `api/schemas.py` (`extra="forbid"`), thread it through the ingest endpoint, and regenerate `api/openapi.json` (K2 API path).

**Checkpoint**: ingestion writes `description_md` on both paths; `description` is unchanged.

---

## Phase 4: User Story 5 — The split is deterministic, never an LLM (Priority: P1)

**Goal**: the splitter and fact extractor are correct, deterministic, and conservative.

**Independent Test**: EN/FR/DE fixtures split into the right sections byte-identically across runs; unrecognized headings go to `other`; fact patterns match and never guess.

### Tests for US5 (write FIRST, must FAIL) ⚠️

- [ ] T009 [P] [US5] `test_split_fixtures_en_fr_de` in `tests/test_description_sections.py` — EN/FR/DE headings map to the correct section; intro → `about_the_role`; unrecognized heading → `other`; same input twice is byte-identical. FAILS: `split_sections` doesn't exist yet.
- [ ] T010 [P] [US5] `test_key_facts_patterns` in `tests/test_description_sections.py` — salary CHF/EUR/GBP/USD ranges, "k", per-year/month/day, FR/DE ("CHF 120'000", "120.000 €"); absent facts are never emitted. FAILS: `extract_key_facts` doesn't exist yet.

---

## Phase 5: User Story 3 — Sections in reading order (Priority: P1)

**Goal**: the API computes sections on read and the job page renders them in the approved order with the raw-text fallback.

**Independent Test**: a job with headings renders Responsibilities (open) → Requirements (open) → Nice to have → Benefits → About the role → About the company (collapsed) → Other; a job without headings renders its raw description.

- [ ] T011 [US3] Add typed `sections` and `key_facts` models to `api/schemas.py` (not `Any`) and compute them on read in `GET /v1/me/jobs/{id}` (from `description_md` else `description`) (K3/K6).
- [ ] T012 [US3] Render the collapsible sections in `web/src/features/feed/JobPage.tsx` with the U1/U2/U3 open/collapsed defaults and the "Other" block; fall back to the raw description when `sections` is empty.

**Checkpoint**: sections render in order; existing jobs get the best-effort split on read (no backfill).

---

## Phase 6: User Story 1 — Key facts at a glance (Priority: P1)

**Goal**: the key-facts row surfaces salary/languages/seniority/contract/on-site/start date only when stated.

**Independent Test**: a posting stating a salary and languages shows them; one stating neither shows nothing.

- [ ] T013 [US1] Render the key-facts row in `web/src/features/feed/JobPage.tsx` from the `key_facts` returned by the API, above the summary (design-system components/tokens only, 44 px targets).

---

## Phase 7: User Story 2 — "In short" summary (Priority: P1)

**Goal**: the scorer's existing `summary` renders above the sections, labelled AI-written.

**Independent Test**: a job with a `summary` shows it labelled; one without shows no block.

- [ ] T014 [US2] Render the AI-labelled "In short" block in `web/src/features/feed/JobPage.tsx` from `job.summary` (already plumbed — no new field/LLM).

---

## Phase 8: User Story 6 — A few existing jobs are backfilled for testing (Priority: P3)

**Goal**: an optional, small script re-fetches a chosen handful of jobs to populate `description_md` for validation.

**Independent Test**: running it on a few chosen jobs populates their `description_md`; every other job is untouched.

- [ ] T015 [US6] Implement a small optional re-fetch script (e.g. `scripts/backfill_description_md.py`) that re-fetches a chosen handful of jobs (per the per-source re-fetch list) and writes `description_md`, never blocking ingestion.

---

## Phase 9: Polish & Cross-Cutting Concerns

- [ ] T016 [P] Add a hostile-sanitizer test in `tests/test_description_sections.py` (or `test_html_to_markdown.py`) — `script`/`style`/`iframe` dropped, javascript/data URLs stripped (K5).
- [ ] T017 [P] Add the K4 migration test — a DB without `description_md` → deploy migration adds it → schema-drift audit exits 0, `jobs` row count and data unchanged (K4).
- [ ] T018 [P] Regenerate the web types (`npm run generate:api`) and confirm `check:api` is clean; the guard test that `web/` holds no business rule still passes (K6).
- [ ] T019 Run `specs/050-structured-job-sections/quickstart.md` end-to-end on a DB copy (converter, split determinism, facts, reading order, optional backfill).

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (T001)** → **Foundational (T002–T005)** → all user stories.
- **US4 (T006–T008)** and **US5 (T009–T010)** depend on Foundational.
- **US3 (T011–T012)** depends on US4 (ingestion) + US5 (splitter) — the API reads `description_md` and computes sections.
- **US1 (T013) / US2 (T014)** depend on US3 (the API already returns `key_facts`/`summary`).
- **US6 (T015)** depends on US4 (the re-fetch writes `description_md`).
- **Polish (T016–T019)** after US1–US3.

### User Story Dependencies

- **US4** and **US5** are independent of each other after Foundational.
- **US3** depends on US4 + US5.
- **US1 / US2** depend on US3 (the computed/typed API fields).
- **US6** depends on US4.

### Parallel Opportunities

- T009 and T010 (US5 tests) can be written in parallel.
- T016/T017/T018 (polish) are independent of each other.
- After Foundational, US4 (T006–T008) and US5 (T009–T010) can proceed in parallel.

---

## Implementation Strategy

### MVP First (sections render for new jobs)

1. Foundational (T001–T005): converter, splitter, `description_md`, migration.
2. US4 (T006–T008): ingestion writes `description_md` on both paths.
3. US5 (T009–T010): splitter/fact tests green.
4. US3 (T011–T012): API computes + job page renders sections.
5. **STOP and validate**: a new job with headings renders as collapsible sections.

### Incremental Delivery

1. Foundational → converter + splitter + column.
2. US4 → `description_md` from JobSpy + HTML sources.
3. US5 → deterministic split/facts, tested.
4. US3 → sections render (MVP).
5. US1 → key-facts row.
6. US2 → "In short" block.
7. US6 → optional re-fetch script.
8. Polish → sanitizer, migration, web types, quickstart.

---

## Notes

- [P] = different files, no dependency on incomplete tasks.
- The split and facts are **computed on read**, never stored (K3) — no backfill job for sections.
- `description` stays plain text (source of truth + fallback); only `description_md` is added.
- The K4 migration is `ALTER TABLE ADD COLUMN` (nullable), never a rebuild of `jobs`.
- UI work is gated on the PO's approval of `S050-Job-quickread` (mockups/README.md).
