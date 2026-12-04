# Specification Quality Checklist: Web front foundation (046)

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-12-03
**Feature**: [spec.md](../spec.md)

## Content Quality

- [~] No implementation details (languages, frameworks, APIs) — deliberate exception: this spec's job is to fix the `web/` stack (constitution: "fixée par sa première spec") and the auth mechanism (PO decisions D1/D2). Libraries, file layout and the session mechanism are left to the plan.
- [x] Focused on user value and business needs
- [x] Written for non-technical stakeholders (user stories); FRs are technical by nature
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [~] Success criteria are technology-agnostic — SC-006 names Lighthouse as the measuring tool
- [x] All acceptance scenarios are defined
- [x] Edge cases are identified (forged identity headers, CSRF, allowed-list misconfig, month end)
- [x] Scope is clearly bounded (Non-goals)
- [x] Dependencies and assumptions identified (Tailscale identity headers to verify in plan)

## Feature Readiness

- [x] All functional requirements have clear acceptance criteria
- [x] User scenarios cover primary flows
- [x] Feature meets measurable outcomes defined in Success Criteria
- [~] No implementation details leak into specification — see first item

## Notes

- 2026-12-04 `/speckit-clarify`: 4 questions answered (R0 scope = foundation + read-only Feed; score chips only; 12 h sessions; home-screen install, no offline). Tailscale identity headers verified against Tailscale docs. Re-validated: all items unchanged.

- Highest risk for `/speckit-plan` (cto): FR-003, trusting Tailscale identity only via `tailscale serve`, since compose containers reach the API directly at `http://api:8601`.
- Evals gate is mandatory (UI spec + auth change) before `/speckit-implement`.
