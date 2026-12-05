# Feature Specification: Web triage — act on jobs from the phone (roadmap step 8, release R1)

**Feature Branch**: `047-web-triage`

**Created**: 2026-12-05

**Status**: Draft

**Input**: PRD `docs/prd-web-front.md` release R1 ("Status changes (archive, prepare), notes, full filter sheet, search" — UC1, UC2, UC5 single job). PO feedback 2026-12-05 after R0 went live: the app is hard to use because **you can't act on a job**, and **jobs must be filterable**. R1 = actions + the Feed filter sheet; text search moves to a follow-up (R1b).

## Context (verified against source on `main` = `748a3a5`, 2026-12-05)

### What exists
- **Web app (R0, spec 046)**: Feed of `new` jobs only (score chips All / Hot / Solid / Maybe, infinite scroll), read-only job page, bottom nav Feed · Applications · Network · More (the last three are placeholders). Signed in by Tailscale identity with scopes `read:me`, `write:me`, `tasks:run`; writes are already protected by the Origin check.
- **API**:
  - `PUT /v1/me/jobs/{id}/status` — body `status`, `occurred_at`, `notes`. Lifecycle statuses (`applied`, `interviewing`, `offer`, `rejected`, `withdrawn`) require a date and go through `record_lifecycle_event`, which enforces allowed transitions. Other statuses go through `set_status` with no transition check.
  - `POST/PATCH/DELETE /v1/me/jobs/{id}/events` — lifecycle events.
  - `GET /v1/me/feed` — filters `status` (one value) and `min_score` only.
  - Statuses: `new, queued, ready, applied, interviewing, offer, rejected, withdrawn, archived, expired`.
- **Gaps** (for the plan, not decided here): the API does not say which next statuses are allowed for a job; there is no way to save a note without changing the status; the feed cannot list several statuses at once; the feed cannot filter on the job attributes it already returns (`work_mode`, `geo_zone`, `company_size`, `contract_type`, `company_country`, `industry_sector`, `language_required`, `source`, `posted_date`, `monitored_company_id`), and nothing lists the values available for each filter. With 2,200+ `new` jobs, filtering must happen on the server, not in the browser.
- **Design**: approved canvas (046 mockups, version `1796325083-d339`): Job screen with an action bar, Applications screen with status tabs. Design system "Quiet Cockpit" incl. `ActionBar`, `StatusPill`, `accent-fg`.

### Rules that apply
- Constitution 2.1.2. Principle IV: status transitions are deterministic and live in `core/`; the web app never decides which transition is allowed (PRD guard test: no business rule in `web/` that exists in `core/`). Principle VII: least privilege, tailnet only. Principle XI: flag, rollback, no schema deploy at month end, definition of done.
- Streamlit stays available; status changes made in either UI must show in the other.

## Clarifications

### Session 2026-12-05

- Q: What makes the R0 app hard to use? → A: You can't act on a job. R1 is cut to actions; ~~filters and search move to R1b~~ (filters brought back, see below).
- Q: What does archiving ask for? → A: A reason picked from a short fixed list, plus optional text (FR-001).
- Q: Swipe actions in the Feed in R1? → A: Yes (Story 5, FR-011).
- Q: Applications tab in R1? → A: Yes, simple lists by stage; tapping opens the job page (Story 3, FR-010).
- Q (PO, same day): Filters in R1 too? → A: Yes, the Feed filter sheet is back in R1 (Story 6, FR-017–FR-022). Text search stays in R1b.

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Decide on a job from its page (Priority: P1)
On my phone I open a job from the Feed and, in one or two taps, archive it (with a reason) or put it on my "to prepare" list. The job leaves the Feed and I'm back where I was in the list.

**Why this priority**: This is the reason the app is hard to use today; without it, every decision goes back to Streamlit on the laptop.

**Independent Test**: Open a `new` job, archive it with a reason → it is `archived` with that note in Streamlit too, and it's gone from the Feed. Open another, tap "To prepare" → it's `queued`.

**Acceptance Scenarios**:
1. **Given** a `new` job, **When** I tap Archive and pick a reason, **Then** the job becomes `archived` with the reason saved as its note, and I return to the Feed at the same scroll position without that job.
2. **Given** a `new` job, **When** I tap "To prepare", **Then** the job becomes `queued` and leaves the Feed.
3. **Given** I just archived or queued a job, **When** I tap Undo within a few seconds, **Then** the job is back to its previous status and note, and back in the Feed.
4. **Given** the change fails (network, server), **When** I act, **Then** I see that it didn't work, and the job keeps its status and its place.

### User Story 2 — Track an application on its job page (Priority: P1)
For a job I'm working on, I mark it as applied with the right date, then later record an interview, an offer, a rejection or that I withdrew, each with its date.

**Why this priority**: Without it the Applications list (Story 3) shows stale statuses and I still need Streamlit after every application.

**Independent Test**: On a `queued` job, mark applied with yesterday's date → status `applied`, a lifecycle event dated yesterday, visible in Streamlit's timeline.

**Acceptance Scenarios**:
1. **Given** a job, **When** I open its actions, **Then** I see only the next statuses the system allows for its current status.
2. **Given** a `queued` or `ready` job, **When** I mark it applied, **Then** I must confirm a date (default today, editable, not in the future), and the job becomes `applied` with that date.
3. **Given** an `applied` job, **When** I record interviewing, offer, rejected or withdrawn, **Then** the date is required and a note is optional (kept for rejected and withdrawn).
4. **Given** the system refuses a transition, **When** I try it, **Then** I see a plain message and nothing changes.
5. **Given** a job page, **When** it loads, **Then** I see its current status, my note and its lifecycle events with dates (read-only).

### User Story 3 — See the jobs I've acted on (Priority: P1)
The Applications tab lists my jobs by stage: **To prepare** (queued, ready) · **Sent** (applied) · **In process** (interviewing, offer) · **Closed** (rejected, withdrawn, archived, expired). Tapping one opens its job page, where the actions live.

**Why this priority**: Once a job leaves the Feed it must be findable; otherwise acting feels like losing it.

**Independent Test**: Queue a job → it appears under To prepare; mark it applied → it moves to Sent.

**Acceptance Scenarios**:
1. **Given** jobs in several statuses, **When** I open Applications, **Then** each tab lists exactly the jobs in its statuses, most recently changed first, with a count per tab.
2. **Given** a status change from the job page or from Streamlit, **When** I come back to Applications, **Then** the lists reflect it.

### User Story 4 — Keep a personal note on a job (Priority: P2)
On a job page I write or edit a short note (why it's interesting, who referred me) without changing the job's status.

**Independent Test**: Edit the note of a `queued` job → note saved, status and history unchanged, note visible in Streamlit.

**Acceptance Scenarios**:
1. **Given** a job, **When** I save a note, **Then** the note is stored, the status is unchanged and no status history entry is added.
2. **Given** I leave the page with unsaved note changes, **When** I navigate away, **Then** I'm warned before losing them.

### User Story 5 — Triage straight from the Feed (Priority: P2)
In the Feed I swipe a row to archive it or to queue it, without opening the job.

**Independent Test**: Swipe a row → same result as Story 1, with Undo.

**Acceptance Scenarios**:
1. **Given** a Feed row, **When** I swipe left, **Then** the archive-reason picker opens; **When** I swipe right, **Then** the job is queued.
2. **Given** a device without touch (desktop), **When** I use the Feed, **Then** the same two actions are reachable from the keyboard or a row menu.

### User Story 6 — Filter the Feed (Priority: P1)
In the Feed I open a filter sheet and narrow the 2,200+ new jobs to what I care about today — e.g. remote or Europe, scale-ups, posted in the last 14 days, French or English — and see how many jobs match. The filters stay when I open a job and come back.

**Why this priority**: Without filters the Feed is too long to triage; acting on jobs only helps once I can find the right ones.

**Independent Test**: Set work mode = Remote and posted within 14 days → every listed job matches both, the count matches the list, and the same filters are still applied after opening and closing a job.

**Acceptance Scenarios**:
1. **Given** the Feed, **When** I open the filter sheet, **Then** I can filter by: posted within (7 / 14 / 30 days / any), work mode, geo zone, country, company size, sector, language, contract type, source, and "monitored companies only"; the score chips stay as they are.
2. **Given** I pick several values in one filter, **When** I apply, **Then** jobs matching any of them are shown; **Given** I set several filters, **Then** jobs must match all of them.
3. **Given** filters are active, **When** I look at the Feed, **Then** I see how many filters are active and how many jobs match, and I can clear all in one tap.
4. **Given** filters are active, **When** I open a job and come back, reload, or share the Feed link, **Then** the same filters are applied.
5. **Given** a job with an unknown value for a filtered attribute, **When** I filter, **Then** "Unknown" is a value I can pick, and unknown jobs are not silently dropped when that filter is not set (Principle IX).
6. **Given** a combination that matches nothing, **When** I apply it, **Then** I see an empty state with a way to clear filters.

### Edge Cases
- The same job was changed in Streamlit since I loaded it: the app shows the current status after the action and doesn't silently overwrite a newer lifecycle event (the server's transition check decides).
- Undo after the job was already changed elsewhere: Undo is refused with a message rather than overwriting.
- A job whose status is `expired` or `archived`: actions offered are those the system allows (e.g. back to `new`), never hard-coded in the app.
- Backdated events: the date picker never silently uses "now" when I picked another date; dates in the future are refused.
- Two quick taps on the same action produce one change, not two.
- An unscored job is acted on like any other (Principle IX).

## Requirements *(mandatory)*

### Functional Requirements
- **FR-001**: From the job page the user can archive a job; archiving requires a reason, chosen from a short fixed list (not a PM role · location / remote · seniority · company · already seen · other) with optional free text. The reason is saved as the job's note.
- **FR-002**: From the job page the user can move a `new` job to `queued` ("To prepare") in one tap.
- **FR-003**: After archive or queue, the user returns to the Feed at the same scroll position, the job no longer appears, and an Undo control is shown for at least 5 seconds.
- **FR-004**: Undo restores the previous status and note exactly. If the job changed elsewhere in the meantime, Undo is refused with a message.
- **FR-005**: The actions offered for a job are exactly the next statuses the system allows for its current status; the web app holds no transition rules of its own.
- **FR-006**: Lifecycle statuses (applied, interviewing, offer, rejected, withdrawn) require a date: default today, editable, never in the future. Rejected and withdrawn accept an optional note.
- **FR-007**: A refused or failed change leaves the job unchanged and tells the user in plain words what happened.
- **FR-008**: The job page shows the current status, the note, and the lifecycle events with their dates (editing or deleting events is out of scope).
- **FR-009**: The user can save a note on a job without changing its status and without adding a status history entry. Unsaved changes trigger a warning on leave.
- **FR-010**: The Applications tab lists jobs in four tabs — To prepare (queued, ready), Sent (applied), In process (interviewing, offer), Closed (rejected, withdrawn, archived, expired) — most recently changed first, with counts, paged like the Feed.
- **FR-011**: The Feed supports swipe left (archive, opens the reason picker) and swipe right (queue) on touch devices, and the same actions via keyboard or a row menu elsewhere.
- **FR-012**: Every change made in the app is visible in Streamlit and vice versa, with no extra step.
- **FR-013**: Every write is attributed to the signed-in user and logged like other API writes; writes are only accepted from the app's own origin (as in R0).
- **FR-014**: Repeated taps on the same action result in a single change.
- **FR-015**: The new screens meet the R0 accessibility bar (zero failing accessibility audits, light and dark, mobile and desktop) and the 44 px touch-target minimum.
- **FR-017**: The Feed has a filter sheet with: posted within (7 / 14 / 30 days / any), work mode, geo zone, country, company size, sector, language, contract type, source, monitored companies only. It combines with the existing score chips.
- **FR-018**: Within a filter, selected values combine with OR; across filters, with AND.
- **FR-019**: Each filter offers only values that exist in the data, including "Unknown"; labels are the same as the Feed badges.
- **FR-020**: Filtering is applied to the whole Feed, not only the jobs already loaded, and the matching count is exact.
- **FR-021**: Active filters live in the Feed's address (no storage in the database), so they survive opening a job, going back, reloading and sharing the link.
- **FR-022**: The Feed shows the number of active filters and of matching jobs, offers "clear all", and shows an empty state with "clear filters" when nothing matches.
- **FR-016**: R1 is behind the existing `web_front_enabled` flag (or its own sub-flag if the plan needs one), so writes can be switched off in under a minute without a redeploy.

### Key Entities
- **Job status**: one of the ten statuses, owned by `core/`; transitions decided server-side.
- **Archive reason**: a fixed list of labels plus optional text, stored as the job's note.
- **Lifecycle event**: dated event (applied, interview, decision received, withdrawn) already stored per job.
- **Note**: free text per user and job.

### Out of scope (R1b and later)
- Text search (title, company, description) and filters on the Applications tab → **R1b**.
- Saved filter presets (named views) → later.
- Starting the cv_agent from "Prepare", the Application workspace, documents → **R2**.
- Editing or deleting lifecycle events, "add past event", interviews with people → R1b/R2.
- Month-end batch update → R2.
- Network, More, Reports screens.

## Success Criteria *(mandatory)*
- **SC-001**: Triage of 20 Feed jobs (open, decide, back) on the phone takes under 3 minutes.
- **SC-002**: Over the 7 days after release, the PO doesn't need Streamlit for any daily triage or single-job status update.
- **SC-003**: 100 % of status changes made in the app show the same status, note and dates in Streamlit.
- **SC-004**: Undo restores the previous state in 100 % of tested cases, and is refused (not applied) when the job changed elsewhere.
- **SC-005**: Zero failing accessibility audits on the new screens (light/dark, mobile/desktop).
- **SC-007**: With any filter combination, the first page of results shows in under 2 seconds on the phone, and every listed job matches the active filters.
- **SC-006**: The nightly run, tracker smoke test, parity script and FELFEL/Lausanne cases stay green (definition of done).

## Assumptions
- Archive reasons: a fixed list is faster on the phone than free text and still satisfies "archived needs a note" (PRD UC5). The exact labels can change without a spec change.
- "To prepare" = `queued`. Launching the CV agent from it is R2; until then the job simply waits in Applications › To prepare.
- The approved 046 canvas (Job action bar, Applications tabs) is the design source; only the archive-reason picker, the date sheet and the Undo toast are new, small components to add to the design system before implementation.
- `ready` jobs are produced by the existing CV workflow; R1 doesn't create them, it only lists them.
- Single user (Jean Claude); the `user_id` seam is kept.
