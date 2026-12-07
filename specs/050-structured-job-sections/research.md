# Research — Structured job sections (050)

## D1 — HTML → Markdown at ingestion (no new dependency)

- **Decision**: a small deterministic `core/html_to_markdown.py` converts the source's HTML description to Markdown using `beautifulsoup4` (already a dependency), covering headings (`h1`–`h6`), paragraphs, ordered/unordered lists, links, and emphasis. It writes a new `jobs.description_md` column and leaves `jobs.description` (plain text) unchanged. Sources that no longer have HTML (JobSpy: LinkedIn/Indeed) leave `description_md` NULL.
- **Rationale**: the constitution requires justifying every new dependency; the transform is a bounded, deterministic subset already supported by `react-markdown` on the front.
- **Alternatives considered**: (a) `markdownify`/`html2text` — battle-tested but a new dependency for ~100 lines; (b) keep flattening and split flat text everywhere — loses structure at the source, the root cause.

## D2 — Deterministic section split (no LLM)

- **Decision**: `core/description_sections.py` splits the Markdown (or flat) description into the six sections + "Other" by matching headings against a curated, versioned EN/FR/DE vocabulary, then assigns text-before-first-heading to "About the role" and unrecognized headings to "Other" in document order. Conservative rules (heading phrase at sentence/line start, title-case or followed by a list-like run) avoid matching the words mid-sentence.
- **Rationale**: Principle IV — structured fields that drive the UI are derived deterministically; the same input must give the same output.
- **Alternatives considered**: (a) LLM split — rejected (non-deterministic, Principle IV); (b) regex-only heading detection — rejected (too many false positives on words like "requirements").

## D3 — Key facts (deterministic, only when stated)

- **Decision**: the same module extracts the key facts (salary range, required languages, seniority, contract type, on-site/remote, start date) with EN/FR/DE patterns; facts already in the catalogue (work mode, contract type, language) come from the catalogue. Each fact is present only when stated — never guessed.
- **Rationale**: these are the facts that force a click to the original; guessing would erode trust.
- **Alternatives considered**: LLM extraction — rejected (Principle IV); show all catalogue fields — rejected (noise).

## D4 — New fields, not a format change

- **Decision**: add `jobs.description_md`, `jobs.sections`, `jobs.key_facts`; keep `jobs.description` as-is (source of truth + fallback). All readers of `description` (scorer prompt, cv_agent, dedup/fingerprint, parity, Streamlit) are untouched.
- **Rationale**: expand/contract (Principle XI); switching `description`'s meaning would ripple through every reader.
- **Alternatives considered**: change `description` to Markdown — rejected (ripples everywhere, breaks parity).

## D5 — Backfill is a small test aid

- **Decision**: backfill is an optional, small, resumable script that gives a chosen handful of existing jobs sections (re-fetch where the source supports a clean per-job fetch, else flat-text split). It is not a catalogue migration and never blocks ingestion.
- **Rationale**: the PO confirmed sections are for newly scraped jobs; the catalogue is not the target.
- **Alternatives considered**: full-catalogue re-fetch — rejected (aggregators rate-limit hard, archived jobs don't matter, and the PO doesn't want it).

## D6 — Summary path (already plumbed)

- **Decision**: reuse the scorer's existing `summary` for "In short". It flows scorer → `jobs.summary` → `GET /v1/me/jobs/{id}` (`JobPrepare.summary`) → `toFeedJob` (`FeedJob.summary`) → job page. Only the render is new.
- **Rationale**: no new LLM call; the prose is already produced and labelled.
- **Alternatives considered**: a new dedicated summary — rejected (redundant LLM call).
