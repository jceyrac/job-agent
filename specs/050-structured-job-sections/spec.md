# Feature Specification: Structured job sections

**Feature Branch**: `050-structured-job-sections`

**Created**: 2026-12-07

**Status**: Draft

**Input**: User description: "050-structured-job-sections — Keep each source's original description formatting at ingestion (HTML → Markdown) instead of flattening it; split it into fixed sections (About the role, Responsibilities, Requirements, Nice to have, Benefits, About the company) by heading rules in English/French/German, with no LLM (Principle IV); backfill existing jobs by re-fetching where possible, else a best-effort split of the flat text; the job page renders the sections as collapsible blocks per the Job mockup, with the raw text as fallback."

## Goal

The user can read a job on the job page and **decide (prepare / archive) without opening the original posting**. Sections, the key-facts row and the AI summary are the means to that end; the measure is a sub-30-second decision on a representative sample.

## Context

Job descriptions are the highest-signal part of a posting, but today they are flattened to plain text at ingestion (HTML stripped), so headings, bullets and section boundaries are lost, and the job page shows one undifferentiated wall of text. This feature (a) keeps the original structure at ingestion, (b) splits the description into the six sections the Job mockup already draws, (c) surfaces the facts and the one-paragraph summary that usually force a click through to the original, and (d) renders it all so a decision can be made in place. The split and the fact extraction are deterministic — heading/pattern matching against a curated EN/FR/DE vocabulary, never an LLM (Principle IV). The stored `description` field stays plain text today; new fields carry the structured data (expand/contract).

## Clarifications

### Session 2026-12-07

- Q: Should backfill cover the existing catalogue, or only new jobs? → A: Sections are for newly scraped jobs going forward; backfill is a small, optional aid that gives only a few existing jobs sections for testing, not the whole catalogue.
- Q: When is the coverage target (share of new jobs with ≥ 2 sections) pinned? → A: Deferred to plan time — measure the baseline after the ingestion change ships.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Key facts at a glance (Priority: P1)

At the top of the job page the user sees the facts that usually force a click to the original — salary range, required languages, seniority, contract type, on-site days / remote policy, start date — but only when the posting states them.

**Why this priority**: these facts are the single fastest decision signal, and they are exactly what people open the original for.

**Independent Test**: on postings that state these facts, the row shows them; on postings that don't, the row omits them rather than guessing. Facts already in the catalogue (work mode, contract type, language) come from the catalogue.

**Acceptance Scenarios**:

1. **Given** a posting that states a salary range and required languages, **When** the user opens the job page, **Then** those two facts appear in the key-facts row.
2. **Given** a posting that does not state a start date, **When** the user opens the job page, **Then** no start-date fact is shown (never guessed).
3. **Given** a fact already known to the catalogue (e.g. contract type), **When** the user opens the job page, **Then** that fact is taken from the catalogue, not re-extracted.

### User Story 2 - "In short" summary (Priority: P1)

Above the sections the user sees the scorer's existing one-paragraph `summary`, labelled as AI-written.

**Why this priority**: it already exists and is prose (allowed by Principle IV) — it gives the decision at a glance with no new model call.

**Independent Test**: a job with a scorer `summary` shows it above the sections with an "AI-written" label; a job without one shows no summary block.

**Acceptance Scenarios**:

1. **Given** a job with a scorer `summary`, **When** the user opens the job page, **Then** the summary renders above the sections, labelled AI-written.
2. **Given** a job without a `summary`, **When** the user opens the job page, **Then** no "In short" block is shown.

### User Story 3 - Sections in reading order (Priority: P1)

The description renders as named, collapsible sections in a fixed reading order, with the raw text as fallback.

**Why this priority**: this is the visible outcome the feature exists for, and the order is what makes it scannable.

**Independent Test**: on a posting with recognizable headings, the page renders the sections in the fixed order with the right default open/collapsed state; a posting with no recognizable headings renders the raw description unchanged.

**Acceptance Scenarios**:

1. **Given** a posting with all six headings, **When** the user opens the job page, **Then** the order is Responsibilities (open) → Requirements (open) → Nice to have → Benefits → About the role → About the company (collapsed), after the key facts and the summary.
2. **Given** text before the first heading (the usual intro paragraph), **When** the user opens the job page, **Then** it is shown as "About the role" — collapsed when other sections exist, open when it is the only text.
3. **Given** a heading outside the vocabulary (e.g. "The team"), **When** the user opens the job page, **Then** that block keeps its own heading and appears in document order inside a collapsed "Other" block at the end, not dropped.
4. **Given** legal boilerplate (equal opportunity, privacy notices), **When** the user opens the job page, **Then** it is folded into the collapsed "Other" block.

### User Story 4 - Ingestion keeps the original formatting (Priority: P1)

When a posting is ingested, its description keeps the original structure (headings, lists) by converting HTML to Markdown, stored in a new field alongside the existing plain-text `description`.

**Why this priority**: the section split and fact extraction are only possible on structured text; flattening at ingestion is the root cause of the wall of text.

**Independent Test**: ingesting a posting whose HTML has a heading and a list yields a new Markdown field that still carries the heading and list markers, while the existing `description` field is unchanged.

**Acceptance Scenarios**:

1. **Given** a source posting with heading tags and lists, **When** it is ingested, **Then** the new Markdown field preserves those headings and list markers, and the plain-text `description` is left as it is.
2. **Given** a source posting that is already plain text (no markup), **When** it is ingested, **Then** the description is stored unchanged (no loss, no invented structure).

### User Story 5 - The split is deterministic, never an LLM (Priority: P1)

The description is split into the six sections and facts are extracted by deterministic heading/pattern matching; the same input always produces the same output.

**Why this priority**: Principle IV — structured fields that drive the UI must be derived deterministically; an LLM split would be non-deterministic and could silently corrupt section boundaries.

**Independent Test**: the same description, fed twice, produces byte-identical sections and facts; a fixed set of EN/FR/DE headings each map to the correct section with no model call.

**Acceptance Scenarios**:

1. **Given** the curated heading vocabulary, **When** a heading "Your responsibilities" (or "Missions" or "Deine Aufgaben") is matched, **Then** its following content lands in "Responsibilities".
2. **Given** the same description, **When** the splitter and fact extractor run twice, **Then** the output is identical.
3. **Given** a heading that isn't in the vocabulary, **When** the splitter runs, **Then** that content stays in "Other" with its own heading rather than being misassigned.

### User Story 6 - A few existing jobs are backfilled for testing (Priority: P3)

A small, optional backfill gives a handful of existing jobs sections, so the feature can be validated on real data — but the bulk of existing jobs stay as they are; new jobs get sections at ingestion going forward.

**Why this priority**: it's a validation aid, not the value — the catalogue isn't the target; newly scraped jobs are.

**Independent Test**: a backfill run gives a chosen handful of existing jobs sections (re-fetch where the source supports it, else a flat-text split), and leaves every other job untouched.

**Acceptance Scenarios**:

1. **Given** a chosen existing job whose source supports per-job re-fetch, **When** backfill runs, **Then** it re-fetches and splits the original into sections.
2. **Given** a chosen existing job whose source does not support re-fetch (or whose URL is dead), **When** backfill runs, **Then** it makes a best-effort split of the flat text.
3. **Given** an existing job not in the backfill set, **When** backfill runs, **Then** it is left untouched.

### Edge Cases

- A posting with no headings at all → raw text fallback, no sections.
- A heading repeated → later occurrences append to the same section.
- Headings in a language we don't curate → unattributed text in "Other", not misassigned.
- A posting whose HTML is malformed or empty → description stays as-is, no failure.
- Flat-text split: heading words also appear mid-sentence ("…meets the requirements of…"); use conservative rules (heading phrase at sentence start, title-case or followed by a list-like run) and measure precision — below the gate, show the raw text instead of a wrong split.
- Markdown conversion must not break the existing description renderer (links, code, emphasis).
- Backfill must never block ingestion or the nightly run (Principle XI).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Ingestion MUST convert a source's original description formatting (HTML) to Markdown into a **new** `description_md` field, preserving headings and lists, and MUST leave the existing plain-text `description` field unchanged.
- **FR-002**: A deterministic splitter MUST divide the Markdown description into the fixed sections — About the role, Responsibilities, Requirements, Nice to have, Benefits, About the company — by matching headings against a curated EN/FR/DE vocabulary, stored in a `sections` field.
- **FR-003**: The split and the key-fact extraction MUST NOT use an LLM or probabilistic model (Principle IV); the same input MUST produce the same output.
- **FR-004**: A deterministic key-fact extractor MUST surface salary range, required languages, seniority, contract type, on-site days / remote policy, and start date, **only when stated** (never guessed); facts already in the catalogue come from the catalogue.
- **FR-005**: The job page MUST render, top to bottom: key facts → the AI-labelled `summary` → sections in the fixed reading order (Responsibilities open, Requirements open, Nice to have, Benefits, About the role, About the company collapsed, then "Other"), and MUST fall back to the raw description when no sections exist.
- **FR-006**: Text before the first heading MUST be treated as "About the role"; headings outside the vocabulary MUST keep their own heading and appear in document order inside "Other".
- **FR-007**: Backfill MUST be an optional, small-scale step that gives a chosen handful of existing jobs sections (re-fetch where the source supports a clean per-job fetch, else a best-effort flat-text split); new jobs get sections at ingestion, and the rest of the catalogue is left untouched.
- **FR-008**: The flat-text split MUST use conservative rules and MUST be gated by a measured precision threshold — below it, the raw text is shown instead of a wrong split.
- **FR-009**: The heading vocabulary MUST be editable without a deploy, versioned in git, with fixture tests run on every change.
- **FR-010**: Backfill MUST be optional and never block ingestion or the nightly run (Principle XI).

### Key Entities

- **Job description** — the plain-text source (unchanged today).
- **description_md** — the Markdown rendering of the original structure (new field).
- **sections** — the deterministic split into zero-to-six named sections plus "Other" (new field).
- **Key facts** — the deterministically extracted facts shown only when stated.
- **Heading vocabulary** — the curated EN/FR/DE heading → section mapping (versioned prose).
- **Backfill record** — per job: re-fetched vs. best-effort split, and when.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On a sample of 20 recent jobs across sources, the PO can decide (prepare / archive) from the job page alone in ≤ 30 s per job, without opening the original, for ≥ 16 of 20.
- **SC-002**: A coverage measure is recorded — the share of new jobs per source that get ≥ 2 recognized sections — with a target set at plan time.
- **SC-003**: The same description splits and extracts facts byte-identically across runs (determinism, zero LLM calls).
- **SC-004**: Flat-text split precision, measured on 50 sampled flat jobs reviewed by the PO, meets the ≥ 90 % gate; below it the raw text is shown.
- **SC-005**: A backfill run gives the chosen handful of existing jobs sections and leaves the rest untouched, without ever blocking ingestion or the nightly run.
- **SC-006**: The job page renders key facts, the AI summary, and the sections in the fixed order; a job with no recognizable headings renders its raw description unchanged.

## Assumptions

- The six sections and the Job mockup already exist and are approved (046 `Job` / 047 `R1-Job-tracked`); an updated board showing the key-facts row and the "In short" block is drafted for PO approval before UI work (U4).
- Markdown rendering already exists (spec 047); this feature changes what is stored and how it's split, not the renderer.
- The scorer's `summary` already exists and is reused as-is for "In short" (no new LLM call).
- The curated heading vocabulary is versioned prose (Principle II) editable without a deploy; the splitter and fact extractor are code.
- Re-fetch applies only to sources with a clean per-job fetch (e.g. Greenhouse/ATS APIs and sites already scraped by URL); aggregator-sourced jobs (LinkedIn/Indeed via JobSpy) get the flat-text split.
- The existing `description` field is left unchanged; `description_md` and `sections` are additive (expand/contract).
