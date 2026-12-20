# Feature Specification: Applications part 2 — editable timeline and batch update (spec 058)

**Feature Branch**: `058-applications-timeline-batch` (worktree `/Users/jeanclaudevd/AI-Suite/job_agent-058`, from `main` at `a6fd573`)
**Created**: 2026-12-20
**Status**: Draft, for the PO's review. Mockups approved 2026-12-20 (`mockups/`).
**Roadmap**: PRD `docs/prd-web-front.md` release R2 (Applications), second part: UC5 (apply and track the lifecycle) and UC6 (month-end batch update). R2 part 1 was spec 054.
**Input**: Jean Claude, 2026-12-20: "let's do R2 part 2 (timeline + batch)"; then "Maybe we should be able to select a date range instead with a filter tool like for the job feed?"; then mockups approved.

## Why

The PO updates his applications in one sitting at the end of the month, with dates in the past. Today that still happens in Streamlit (`tracker_views/job_detail.py` timeline, spec 030), one job at a time. The web front shows the timeline read-only (`web/src/features/feed/JobPage.tsx`) and can change one status at a time with a date (R1). This spec moves the last everyday Streamlit task to `web/`: editing the timeline, and updating many applications at once.

## What exists (read from the code, `main` at `a6fd573`)

- API: `PUT /v1/me/jobs/{id}/status` (lifecycle statuses require `occurred_at`; `rejected`/`withdrawn` take notes), `GET /v1/me/jobs/{id}/next-statuses`, undo of the last status change, `POST/PATCH/DELETE /v1/me/jobs/{id}/events` (event types `application_submitted`, `interview_invited`, `interview`, `decision_received`, `withdrawn`; `outcome` positive/negative; `occurred_at`; `notes`). Events live in the `interactions` table.
- `GET /v1/me/applications` (spec 054) lists applications with their preparation badge; no filters, sorted by preparation state.
- No batch endpoint; no field for interview type or round; nothing records "checked, no change".

## User scenarios

### US1 (P1): Fix and complete one application's timeline
On an application's detail page, the PO sees every lifecycle event with its date, taps one to change its date or notes or to delete it, and adds a past event ("Add past event", or "Log interview" from the bottom bar).
- *Independent test*: add an interview dated last Tuesday, change an "Applied" date, delete a wrong event; reload; the timeline shows the changes in date order and the job's status follows the latest status-bearing event.
- Acceptance: (1) the date is required and never prefilled with today; (2) an interview has a type (phone, video, on-site) and a round number; (3) deleting the event that set the current status asks for confirmation and recomputes the status from the remaining events.

### US2 (P1): Find the applications to update
On Applications › Sent, a Filter sheet narrows the list by status (Applied, Interviewing, Offer), by application date (this month, last month, last 3 months, custom from/to) and by last news (any, older than 14/30/60 days). Active filters show as removable chips; the list is ordered oldest news first.
- *Independent test*: with 6 open applications, "Applied: last month" + "Last news older than 30 d" shows exactly the matching ones; removing a chip widens the list.

### US3 (P1): Update several at once
In select mode the PO ticks applications, then chooses one outcome for all (Interviewing, Offer, Rejected, No reply, Withdrawn, No change), one required date for all, optionally a different date per row, optional notes; "Update N" applies it. Updated rows stay visible with a check; one Undo reverts the whole batch.
- *Independent test*: select 3, choose No reply dated 30 Nov with one row overridden to 15 Nov, update, check each job's status and timeline, then Undo and check that all three are back exactly as before.
- Acceptance: (1) a row that cannot take the chosen outcome (not allowed from its status) is shown and skipped with the reason, the others proceed; (2) the batch is all-or-nothing per row, never half-written; (3) Undo restores statuses and removes the events the batch created, and nothing else.

### US4 (P2): Desktop
On a wide screen the same screen is a table with tick boxes and a per-row date column, and the outcome panel on the right (desktop board).

## Requirements

- **FR-001 Timeline editing (web).** The application detail page lists all lifecycle events (newest first), each opening an edit sheet (date, notes, delete). "Add past event" and "Log interview" open the same sheet in create mode. Uses the existing events endpoints.
- **FR-002 Interview details.** An interview event stores a type (`phone`, `video`, `onsite`) and a round (integer ≥ 1). Storage approach is a plan decision (new nullable columns on `interactions`, or a structured field); it must be additive (constitution XI).
- **FR-003 Status follows the timeline.** Adding, editing or deleting a status-bearing event keeps the job's status consistent with the latest such event (the existing rule for the events endpoints; this spec adds a test for delete).
- **FR-004 Applications filters (API).** A new read endpoint `GET /v1/me/applications/tracking` (plan R6; `GET /v1/me/applications` stays the CV-preparation list of spec 054, which misses jobs marked applied without a prepared CV) offers optional filters: `status` (one or more of applied, interviewing, offer, and the closed ones for the Closed tab), `applied_from` / `applied_to` (dates of the `application_submitted` event, or the `applied` status date when no event exists), `last_news_before` (date of the newest lifecycle event or "checked" mark). It returns `applied_at` and `last_news_at` per row and supports `sort=last_news` (oldest first). Without filters, today's behaviour is unchanged.
- **FR-005 Filter sheet (web).** Same pattern as the Feed filter sheet: sections, presets, custom range, removable chips, count on the Filter button, "Show N".
- **FR-006 Batch update (API).** One call applies one outcome to a list of jobs with a default date and per-job date overrides and optional notes. Per job it does exactly what the single-job path does (status change + lifecycle event), in one transaction per job; it returns per-job results (updated / skipped with reason) and a batch id. Whether this is a new endpoint (`POST /v1/me/applications/batch-status`) or the front looping over the single-job endpoint is a CTO decision at plan time; the PRD flags atomicity and `status_history` noise.
- **FR-007 Batch undo.** One undo reverts every job the batch changed (status back to its previous value, the batch's events removed). Available until the PO leaves the screen or starts another batch; server-side so a reload does not lose it within that window.
- **FR-008 Outcomes.** Mapping (to be pinned by tests):
  - Interviewing → status `interviewing`, event `interview_invited`.
  - Offer → status `offer`, event `decision_received` (outcome positive).
  - Rejected → status `rejected`, event `decision_received` (outcome negative), notes as given.
  - No reply → status `rejected`, event `decision_received` (outcome negative), notes "No reply" (plus any notes given).
  - Withdrawn → status `withdrawn`, event `withdrawn`.
  - No change → status unchanged; records a "checked" mark with the date, which counts as last news for the filter. Storage of the mark is a plan decision (additive).
- **FR-009 Dates.** Every date the PO enters is required and never defaults to today; dates in the future are refused; a date earlier than the application's `applied` date is refused with a clear message.
- **FR-010 Accessibility and design.** Tokens only; 44 px targets; tick boxes and radio choices native and labelled; selected state not by colour alone; focus visible; the sheets trap focus and close on Escape.

## Success criteria

- **SC-001** The month-end routine (filter, select about 20, one outcome, a few per-row dates, update) takes under 5 minutes on desktop and is doable on the phone (PRD UC6 target).
- **SC-002** Undo of a 20-job batch restores every job exactly (status, events) — tested.
- **SC-003** After release, the PO stops using Streamlit for status updates (his check after the first month-end).
- **SC-004** No change to the Feed, the CV flow (054) or other tabs' behaviour without filters.

## Assumptions

- "Sent" tab = applications in applied, interviewing or offer; "Closed" = rejected, withdrawn, archived, expired (the tab names on the boards).
- The month-end batch is typically under 50 jobs; no paging needed inside select mode beyond the list's own.
- Single user for now; every row is the PO's (user space, constitution X).

## Non-goals

- Links to people/contacts on interviews (R4 Network).
- Cover letter flow; CV chat (R3).
- Automatic dates from emails (the later monitoring agent).
- Removing Streamlit's timeline (step 10, after parity).

## Open points (recommendation each)

1. **Batch endpoint vs front loop (FR-006).** Recommend a batch endpoint: one request, per-job transactions, a batch id for Undo, and one place to keep `status_history` clean. The loop is simpler but makes Undo and partial failures harder.
2. **Interview type and round storage (FR-002).** Recommend two nullable columns on `interactions` (`interview_type`, `interview_round`), additive, exposed on `LifecycleEvent`.
3. **"No change" mark (FR-008).** Recommend a lightweight `checked` lifecycle event type that is never status-bearing and shows on the timeline as "Checked, no news". Alternative: a `last_checked_at` field on the application (invisible on the timeline).
