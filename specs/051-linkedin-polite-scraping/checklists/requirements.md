# Specification Quality Checklist: LinkedIn polite scraping

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-12-14
**Feature**: [spec.md](../spec.md)

## Content Quality

- [ ] No implementation details (languages, frameworks, APIs) — *accepted exception: a platform-internal spec whose subject is how the ingestion pipeline talks to one source; the PO decisions name the ingest plan and the config switch, and Constitution VIII (plan injection) is a requirement, not a design choice. No language, library or code structure is named.*
- [x] Focused on user value and business needs (jobs flowing again, no block)
- [x] Written for non-technical stakeholders (the PO) — context and numbers are in plain terms
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain (defaults recorded as assumptions A1–A8; A5 and A8 flagged for PO)
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [x] Success criteria are technology-agnostic (counts, days, request totals)
- [x] All acceptance scenarios are defined
- [x] Edge cases are identified
- [x] Scope is clearly bounded (non-goals explicit)
- [x] Dependencies and assumptions identified (ingest plan, parity rule, release process, evals gate)

## Feature Readiness

- [x] All functional requirements have clear acceptance criteria (FR-001–FR-014 map to User Stories 1–4 and SC-001–SC-007)
- [x] User scenarios cover primary flows (normal run, 429 stop and cooldown, unknown-only descriptions, failure trace)
- [x] Feature meets measurable outcomes defined in Success Criteria
- [ ] No implementation details leak into specification — *same accepted exception as above*

## Notes

- Choices made by the spec author that the PO may redirect: description-fetch cap of 150 per run for the catch-up run (A5); the French terms drop out of LinkedIn with the 4-term list (A8); "once a day" = first run of the UTC day (A1); cooldown after a 429 means the next daily run is skipped (A2).
- Open for `/speckit-plan`: where the cooldown and last-run state live exactly, how the known-URL list is bounded in size, and the unit of "known" (URL normalisation).
