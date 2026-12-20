# Evals gate — spec 057 (spec, plan, tasks at `00b02fd`), 2026-12-20

**Reviewer**: evals (Claude, orchestrator chat)
**Verdict**: **PASS with E1–E3**, conditional on the PO confirming the three defaults (see bottom). No re-gate needed once the CTO points C1–C5 and E1–E3 are folded into `plan.md` and `tasks.md`.

## Traceability

| Requirement | Tasks |
|---|---|
| FR-001 retry 60–120 s, 3 per request, 8 per run, timeout stops | T005–T006 (+ C4, C5) |
| FR-002 no cooldown, stale key ignored | T011–T012 |
| FR-003 pacing 35–55 s / 15–30 s | T007–T008 |
| FR-004 one page per call, Switzerland page 2 | T003, T007–T008 |
| FR-005 budget 60 (+ 55-min guard) | T009–T010 (C1: no PM ordering) |
| FR-006 report fields | T013–T014 |
| FR-007 051 rules kept, both ingest paths | T011, T013 (identity test) |
| FR-008 pipeline time, 7200 s | T004, T015 |
| SC-001–SC-003 | T025 watch |
| SC-004 unit coverage | T005, T007, T009, T011, T013 |

## Conditions

- **E1 — Measure the real thing at the probe (T022).** The probe report must include, per request: kind (listing/description), HTTP status, retry number, pause before it. Three searches and five descriptions is small; the point is to confirm one page per call and the retry path on the real image, not the rate.
- **E2 — The watch has a stop rule (T025).** If two runs in a row end `stopped_429`, or refusals exceed 20 % over any 3 runs, the agent reports at once (no waiting for day 7). The PO decides; the agent never changes the switch or the constants on prod.
- **E3 — First-run backlog is expected, not a failure.** The first 3–5 runs will hit the budget of 60 (`cap_hit` true). The watch report says so, and SC-001 counts completed searches, not an empty backlog.

## Notes

- The existing `MAX_RETRIES_PER_RUN` name disappears; make sure no other module or test imports it (grep at T006).
- `docs/infrastructure.md` should state the knobs (the three pause ranges, the two retry limits, the budget) so a later slow-down is a one-line change with a test update.

## PO confirmation needed (blank in the plan prompt)

1. 3 retries per request, 8 refused responses per run.
2. Description budget 60 per run, with the 55-minute guard.
3. One staging probe with LinkedIn on (3 searches, 5 descriptions), only on the PO's explicit go at T022.
