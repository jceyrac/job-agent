# pm-twin + ux-lead + cto — 050 spec review (`386f310`), 2026-12-07: **CHANGES REQUESTED**

The spec covers the mechanics (keep formatting, deterministic split, backfill) well. It misses the **goal** the PO stated: *read a job and decide without opening the original posting*. Sections are a means. Add the following before `/speckit-clarify`.

## pm-twin — goal and scope

- **P1 — State the goal and measure it.** New SC: on a sample of 20 recent jobs across sources, the PO can decide (prepare / archive) from the job page alone in ≤ 30 s per job, without opening the original, for ≥ 16 of 20. Also a coverage SC: share of new jobs per source that get ≥ 2 recognized sections (baseline after ingestion change, target set at plan time).
- **P2 — Key facts row (new story, P1).** At the top of the job page, show the facts that usually force a click to the original, when the posting states them: salary range, required languages, seniority, contract type, on-site days / remote policy, start date. Deterministic extraction (patterns per EN/FR/DE), shown only when found, never guessed. Facts already in the catalogue (work mode, contract type, language) come from there.
- **P3 — "In short" (new story, P1).** Show the scorer's existing one-paragraph `summary` above the sections, labelled as AI-written. It's prose, so allowed by Principle IV, and it already exists; no new LLM call.
- **P4 — Scope of the backfill.** Re-fetch only jobs that can still matter: status `new`, `queued`, `ready`, `applied`, `interviewing`, `offer` (not the ~2,000 archived/expired). Archived jobs get sections only if reopened.

## ux-lead — reading order

- **U1 — Order and default state.** Top to bottom: key facts → In short → **Responsibilities (open)** → **Requirements (open)** → Nice to have → Benefits → About the role/intro → About the company (collapsed). Legal boilerplate (equal opportunity, privacy notices) goes to a collapsed "Other" block at the end.
- **U2 — Text before the first heading** (the usual intro paragraph) is "About the role", collapsed when other sections exist, open when it's the only text.
- **U3 — Unattributed blocks** (headings not in the vocabulary, e.g. "The team") keep their own heading and appear in document order inside "Other", not dropped.
- **U4 — Mockup.** The approved `Job` board shows sections but not the facts row or In short. Draft an updated board for PO approval before UI work.

## cto — risks

- **C1 — Re-fetch load and terms.** Several sources come through aggregators (LinkedIn/Indeed via JobSpy) that don't support fetch-by-URL and rate-limit hard. Re-fetch only sources with a clean per-job fetch (e.g. Greenhouse/ATS APIs, sites we already scrape by URL), rate-limited, resumable; the rest get the flat-text split. List per source which path applies.
- **C2 — Flat-text split precision.** Heading words also appear in sentences ("…meets the requirements of…"). Use conservative rules (heading phrase at a sentence start, title-case or followed by a list-like run), and measure precision on 50 sampled flat jobs reviewed by the PO; below 90 %, show the raw text instead of a wrong split.
- **C3 — Stored format change ripples.** Switching `description` from plain text to Markdown touches everything that reads it: the scorer prompt, the cv_agent, dedup/fingerprints, the parity script, Streamlit. Either keep `description` as today and add `description_md` + `sections` (expand/contract, FR-008's spirit), or prove each reader is unaffected. Recommendation: add new fields, leave `description` untouched for now.
- **C4 — Vocabulary editable without deploy** (Assumption): fine, but versioned in git like other prose config, with the fixture tests run on every change.

**Next:** fold P1–P4, U1–U4 and C1–C4 into the spec, then `/speckit-clarify`.
