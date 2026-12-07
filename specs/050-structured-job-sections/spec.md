# Feature Specification: Structured job sections

**Feature Branch**: `050-structured-job-sections`

**Created**: 2026-12-07

**Status**: Draft

**Input**: User description: "050-structured-job-sections — Keep each source's original description formatting at ingestion (HTML → Markdown) instead of flattening it; split it into fixed sections (About the role, Responsibilities, Requirements, Nice to have, Benefits, About the company) by heading rules in English/French/German, with no LLM (Principle IV); backfill existing jobs by re-fetching where possible, else a best-effort split of the flat text; the job page renders the sections as collapsible blocks per the Job mockup, with the raw text as fallback."

## Context

Job descriptions are the highest-signal part of a posting, but today they are flattened to plain text at ingestion (HTML stripped), so headings, bullets and section boundaries are lost. The job page then shows one undifferentiated wall of text, which is what led to the "Show full description" collapse in spec 047 (J6). We want to preserve the original structure at ingestion, split the description into the six sections the Job mockup already draws (About the role, Responsibilities, Requirements, Nice to have, Benefits, About the company), and render those as collapsible blocks. The split must be deterministic — heading matching against a curated EN/FR/DE vocabulary, never an LLM (Principle IV: prose only; structured fields used for control flow are derived deterministically).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A job opens into named, collapsible sections (Priority: P1)

The user opens a job and sees the description as the six named sections, each a collapsible block, instead of one wall of text. Sections that the posting didn't have are simply absent; the whole raw text remains available as a fallback.

**Why this priority**: this is the visible outcome the whole feature exists for — reading a posting gets faster and the triage decision is better informed.

**Independent Test**: on a job whose description has recognizable headings, the page renders "About the role", "Responsibilities", "Requirements" etc. as collapsible blocks; opening a block shows its text; a posting with no recognizable headings shows the raw description unchanged.

**Acceptance Scenarios**:

1. **Given** a job whose description has "About the role" and "Requirements" headings, **When** the user opens the job page, **Then** those two sections render as collapsible blocks with their content, and the other four sections are absent.
2. **Given** a job whose description has no recognizable headings, **When** the user opens the job page, **Then** the raw description renders as before (no empty section blocks).
3. **Given** a job with sections, **When** the user collapses/expands a block, **Then** only that block toggles and the action bar/targets stay at 44 px.

### User Story 2 - Ingestion keeps the original formatting (Priority: P1)

When a posting is ingested, its description keeps the original structure (headings, lists) by converting HTML to Markdown rather than stripping it to plain text.

**Why this priority**: the section split (US1/US3) is only possible on structured text — flattening at ingestion is the root cause of the wall of text.

**Independent Test**: ingesting a posting whose HTML has `<h3>Responsibilities</h3>` and a `<ul>` yields a Markdown description that still carries the heading and the list markers.

**Acceptance Scenarios**:

1. **Given** a source posting with heading tags and lists, **When** it is ingested, **Then** the stored description preserves those headings and list markers as Markdown.
2. **Given** a source posting that is already plain text (no markup), **When** it is ingested, **Then** the description is stored unchanged (no loss, no invented structure).

### User Story 3 - The split is deterministic, never an LLM (Priority: P1)

The description is split into the six sections by matching headings against a curated English/French/German vocabulary; the same input always produces the same sections.

**Why this priority**: Principle IV — structured fields that drive the UI must be derived deterministically. An LLM split would be non-deterministic and could silently corrupt section boundaries.

**Independent Test**: the same description, fed twice, produces byte-identical sections; a fixed set of EN/FR/DE headings each map to the correct section without any model call.

**Acceptance Scenarios**:

1. **Given** the curated heading vocabulary, **When** a heading "Your responsibilities" (or "Missions" or "Deine Aufgaben") is matched, **Then** its following content lands in "Responsibilities".
2. **Given** the same description, **When** the splitter runs twice, **Then** the output sections are identical.
3. **Given** a heading that isn't in the vocabulary (e.g. "Team"), **When** the splitter runs, **Then** that content stays in the surrounding/unattributed text rather than being misassigned.

### User Story 4 - Existing jobs are backfilled (Priority: P2)

Jobs already in the catalogue (whose descriptions were flattened) get sections back: re-fetch the original posting where it's still reachable, otherwise fall back to a best-effort split of the flat text.

**Why this priority**: the catalogue is the value; new ingestions alone would leave most jobs as walls of text for months.

**Independent Test**: a backfill run re-fetches reachable jobs and splits the flat text of the unreachable ones, recording which jobs got sections from a re-fetch vs. a best-effort split.

**Acceptance Scenarios**:

1. **Given** an existing job whose URL is still live, **When** backfill runs, **Then** it re-fetches and splits the original HTML into sections.
2. **Given** an existing job whose URL is dead, **When** backfill runs, **Then** it makes a best-effort split of the flat text and marks the result accordingly (never blocks ingestion).

### Edge Cases

- A posting with no headings at all (single paragraph) → raw text fallback, no sections.
- A heading repeated (e.g. two "Requirements") → later occurrences append to the same section rather than creating a duplicate.
- Headings in a language we don't curate → treated as unattributed text, not misassigned.
- A posting whose HTML is malformed or empty → description stays as-is, no failure.
- Markdown conversion must not break the existing description renderer (links, code, emphasis).
- Backfill must never block ingestion or the nightly run (Principle XI — housekeeping continues on failure).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Ingestion MUST convert a source's original description formatting (HTML) to Markdown instead of flattening it to plain text, preserving headings and list structure.
- **FR-002**: A deterministic splitter MUST divide a Markdown description into a fixed set of sections — About the role, Responsibilities, Requirements, Nice to have, Benefits, About the company — by matching headings against a curated EN/FR/DE vocabulary.
- **FR-003**: The split MUST NOT use an LLM or any probabilistic model (Principle IV); the same input MUST produce the same output.
- **FR-004**: Content whose heading is not in the vocabulary MUST remain unattributed/raw rather than being forced into a section.
- **FR-005**: The job page MUST render present sections as collapsible blocks per the Job mockup, and MUST fall back to the raw description when no sections exist.
- **FR-006**: Backfill MUST re-fetch reachable jobs to obtain the original structure, and MUST fall back to a best-effort split of the flat text when the posting is unreachable, recording which method was used.
- **FR-007**: Backfill MUST be a separate, resumable step that never blocks ingestion or the nightly run (Principle XI).
- **FR-008**: The section data MUST be stored per job without disturbing the existing raw description field (expand/contract — the raw text remains the source of truth and the fallback).

### Key Entities

- **Job description** — the source text, now stored with its original Markdown structure.
- **Structured sections** — the deterministic split of the description into zero-to-six named sections.
- **Heading vocabulary** — the curated EN/FR/DE heading → section mapping (the deterministic rule set).
- **Backfill record** — which jobs were re-fetched vs. best-effort split, and when.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A curated fixture of EN/FR/DE postings is split with 100% of the recognized headings assigned to the correct section (zero LLM calls).
- **SC-002**: The same description splits byte-identically across runs (determinism).
- **SC-003**: The job page renders the sections as collapsible blocks, and a job with no recognizable headings renders its raw description unchanged.
- **SC-004**: Backfill processes the existing catalogue and records, per job, whether sections came from a re-fetch or a best-effort split.
- **SC-005**: Ingestion and the nightly run remain unaffected — a failed backfill or conversion never stops the pipeline.

## Assumptions

- The six sections and their order match the already-approved Job mockup (046 `Job` / 047 `R1-Job-tracked`).
- Markdown rendering already exists (spec 047); this feature changes what is stored and how it's split, not the renderer.
- The curated heading vocabulary is a config/prose artefact editable without a deploy (Principle II prose path) — the splitter itself is code.
- "Re-fetch where possible" uses the existing scraper/ingestion path and a job's stored URL; jobs without a URL are best-effort only.
- Existing flat descriptions are not retroactively recoverable to full fidelity — best-effort split is accepted as an approximation for dead links.
