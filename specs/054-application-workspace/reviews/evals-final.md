# evals — 054 post-implementation gate (T058), 2026-12-20

**Reviewer**: evals (Claude, orchestrator chat) · **Branch head**: `8ed47e9` (code = `cea5f48`, CI green on both workflows; later commits docs-only)

## Verdict: PASS — proceed to T059–T061. Three notes, no blocker.

## Checked

- **Tasks**: T001–T057 ticked; T049 skipped by PO decision (no browser for Lighthouse; a11y covered by vitest checks and the PO's phone retest). Open: T058 (this gate) and the release tasks T059–T064.
- **PO acceptance on staging**: retest PASS on `8a2c298` (timeline spinner, elapsed time and "taking longer"; full-screen viewer with every page and page chips; Applied enabled after approval). Earlier staging feedback (revision notes R1–R6, actionable findings with Remove it / Keep it, Prepare CV as primary action, apostrophes, redirect to the timeline after revise) is in the branch.
- **T054**: approve → download on staging `cea5f48`: PDF sha256 equals the stored hash and the ETag, size matches, version 1 approved, run in Ready.
- **First-gate additions**:
  - A1 deploy has its own go: kept in T062 (merge approval is not the deploy go).
  - A2 Mac CLI continuity order: in T062 deploy plan and T064.
  - A3 image measured on amd64 with the pinned LibreOffice: spike GO, recorded.
  - A4 identity version per application version: shown in the Versions tab.
- **Safety rules**: no prod writes by agents during 054; LinkedIn off on every staging build of this branch; personal data stays in the DB (guard test).

## Notes

- **N1 Lint findings on the T054 run.** Version 1 carried `facts_numbers` and `unsupported_terms` findings and approval went through. That is the agreed behaviour (Approve is never blocked; findings are shown with Remove it / Keep it). At T060, look at what the two findings pointed to: if either is a false positive on a plain master-CV fact, log it as a follow-up for the lint rules, not a release blocker.
- **N2 Nextcloud publish** is off on staging, so the published-copy check happens on prod at T064 (first real application from the phone): the file in Nextcloud › Job applications must match the downloaded PDF.
- **N3 Before the deploy go (T063)**: the PO creates the dedicated `cv-runner` token (scopes `read:me,write:me` only) and puts it in `/opt/job-agent/.env`; without it the runner starts but cannot work. Cleanups to carry after the release: `ci_gate` checks the checkout instead of the pushed SHA and misparses `2>&1`; staging from main kept LinkedIn on until this merge.
