# Research — 036b Phase 1

All Phase 1 open questions were resolved at `/speckit.clarify` (see spec
"Clarifications" and "Open questions"). No `NEEDS CLARIFICATION` remains for
Phase 1.

## Decisions (from clarify, 2026-11-19/20)

- **Q4 — `unsupported_terms` scope**: compare against **master fact fields only** (profile, competencies, roles, optional sections, education); exclude `_note` and versioning/metadata.
- **Q5 — note splitting**: one item per **line**; per **sentence** when the note is a single paragraph.
- **Q9 — "open source" fact**: the job-agent repo **is public**, so "open source" is a valid master fact.
- **Q11 — critique → `remove` items (US4b)**: deterministic extraction from quoted spans in `factuality_violations` entries **only** (never `notes`/`coverage`); a span becomes a `remove` item only on verbatim-after-normalisation match (case, whitespace, `&`↔`and`, quote style), else `unverified`; delimiters are `"…"` and `« … »` only.
- **Q12 — prose matching (US4c)**: **token-level** (no noun-phrase parser); flag a content word from `ats_keywords`/`gaps` whose stem appears in CV `profile`/`title` and in no master fact field; light **in-house stemmer**; **stop-list** in `lint_config.py` (must include "customer", "success", "partnership"); **no synonym map**.

## Deferred (not Phase 1)

Q3 (`jd_echo` retryable/informational + shingle size) → Phase 2; Q6 (`master_verbatim` N + title), Q7 (master remote), Q8 (`master_check` hard-fail vs warn) → Phase 3; Q10 (merge order) — moot for Phase 1 (US3 is prompts-only, US7 is Phase 3); Q13 (`review-warn` status) → Phase 2, flag last when done.

## Pending (Jean answers separately)

Q1 (Accenture budget currency), Q2 (DAO governance fact) — master facts, do not block Phase 1 code.
