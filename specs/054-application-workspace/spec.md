# Feature Specification: Application workspace (R2, part 1)

**Feature Branch**: `054-application-workspace`
**Created**: 2026-12-15
**Status**: Draft (PO scope answers 2026-12-15, in claude.ai)
**Input**: PRD `docs/prd-web-front.md` R2 (UC3 Prepare an application). PO scope for this spec: **Prepare + Application workspace only**; the lifecycle timeline (UC5 editing, interviews, past events) and the month-end batch (UC6) are later specs. PO usage: occasional, a few targeted applications a month. CV preview: **the rendered PDF**.

## Context (current state)

- A job moves to "To prepare" (`queued`) from the app (R1). The CV agent (`core/cv_agent`, LangGraph, spec 036) is started **by hand on the Mac** from the CLI. It pauses at two human gates:
  - **Gate 1, analysis**: shows score, fit recap, angle, gaps, the proposed contact profile (Swiss/French, spec 038), job title and company. Choices: proceed; adjust (free-text directives, profile override, company/title fix, CV header title override); abort.
  - **Gate 2, approval**: shows the rendered PDF/DOCX (published to Nextcloud), failed lint rules and unresolved self-critique. Choices: approve; reject with revision notes (the agent revises and comes back).
- On approval the job becomes `ready`, the application row stores the analysis and selection, and the files sit in the Nextcloud "Job applications" folder.
- The master CV is served by the API (spec 052); the agent can read it from there (`CV_MASTER_SOURCE`).
- The task queue (spec 043) runs typed tasks with progress events; there is no `cv` task type yet.

The problem: preparing an application needs the Mac, a terminal and the CLI. The PO wants to do it from the phone, see the CV as the employer will, and send it.

## User Scenarios & Testing

### User Story 1 — Prepare from the app (Priority: P1)
On a job I press **Prepare**. A small sheet offers an optional "Directions for the agent" field, then Start. The agent runs straight through to the CV; I can leave and come back. The application shows where it is (analysing, writing, rendering, waiting for my approval, ready, failed).

**Why this priority**: without it nothing else in R2 works from the phone.

**Independent test**: from a job in the feed, Prepare then Start produce a rendered CV waiting for approval, without the Mac terminal.

**Acceptance Scenarios**:
1. **Given** a job in the feed or in To prepare, **When** I press Prepare, **Then** an application exists, the agent starts, and I see its current step.
2. **Given** a preparation already running for this job, **When** I press Prepare again, **Then** no second run starts; I am taken to the running one.
3. **Given** the agent fails (for example the master CV is missing, or rendering fails), **When** I open the application, **Then** I see the failure in plain words and a Retry button; the job stays in To prepare.

### User Story 2 — Fix missing details only when needed (Priority: P1)
The app does not stop at the analysis (CLI gate 1): the run proceeds with my directions and the contact-profile rule. It stops early only when something must be fixed: the job title or company is missing, or the contact-profile rule is unsure. Then the application shows "Needs you" with just those fields.

**Independent test**: a job without a company stops with the Company field; once filled, the run continues to the CV.

**Acceptance Scenarios**:
1. **Given** title, company and contact profile are known, **When** I start, **Then** no stop happens before the CV is ready for approval.
2. **Given** a missing title or company, **Then** the run stops with only those fields; Continue resumes it, Stop ends it and the job stays in To prepare.
3. **Given** the contact-profile rule is unsure (flag), **Then** I choose Swiss or French before it continues.

### User Story 3 — Review the CV and approve or revise (Priority: P1)
When the CV is rendered I see **the PDF itself** in the app and, in a **What changed** tab: what the agent took from my master CV (roles, bullets, competencies and education kept or left out, optional items added), how it wrote the title and profile for this job, the contact profile used, what it did not claim (asked for by the job but not in my master CV), and the master CV version. Lint or self-critique warnings show above the PDF. I approve, or revise with notes and get a new version.

**Independent test**: reject with one note; the next version addresses it and both versions are listed.

**Acceptance Scenarios**:
1. **Given** a rendered CV, **When** I open the application on the phone, **Then** the PDF is readable page by page without leaving the app.
2. **Given** I reject with notes, **Then** the agent revises, a new version appears, and the previous one stays viewable.
3. **Given** I approve, **Then** the job becomes Ready (shown as To prepare › Ready), and the approved version is marked as the one to send.
4. **Given** lint failed or critique is unresolved, **Then** the warning is shown next to Approve; approving stays possible (the PO decides).

### User Story 4 — Download and send (Priority: P1)
From the application I download the approved CV as PDF or Word, then send it myself. After sending I use the existing "Applied" action (R1).

**Acceptance Scenarios**:
1. **Given** an approved application, **When** I tap Download PDF on the phone, **Then** I get the exact file that was approved, named as today (`application_folder_name` convention).
2. **Given** an application with no approved version, **Then** downloads show the latest version with a "Not approved yet" label.

### User Story 5 — Versions (Priority: P2)
Each generation is a version (date, what triggered it: first run or revision notes). I can open any version's PDF. Only one version is "approved".

### Edge Cases
- Master CV missing or invalid → the run fails at start with "Import or fix your master CV" (spec 052).
- Job deleted, expired or archived while a run is waiting at a gate → the run stays resumable; the application shows the job's status.
- The run waits at a gate for days → resumable at any time (the agent already checkpoints).
- Two devices open the same gate → the first decision wins; the second sees "Already decided" and the new state.
- Rendering unavailable (renderer host offline) → the step fails with a clear message and Retry; nothing is lost.
- Very long cover letter or CV → PDF preview still paged and scrollable on a phone.

## Requirements

### Functional Requirements
- **FR-001**: Prepare starts the CV agent for the job as a background task owned by the user; one active preparation per job.
- **FR-002**: The application shows the run's current step and history (started, analysis ready, decision, revision, rendered, approved, failed), updated without a page reload. A run waiting at a gate shows a "Needs you" badge on its row in Applications › To prepare.
- **FR-003**: In the app, the analysis gate (CLI gate 1) is answered automatically with the PO's directions from the Prepare sheet, unless a required detail is missing or the contact-profile rule is flagged; then the app asks only for those fields. The approval gate (CLI gate 2) is answered in the app (approve, or revise with notes). The CLI keeps both gates. A run started in the app is answered from the CLI through `docker compose exec cv-runner python -m core.cv_agent.cli --resume <thread> …` (its checkpoint lives on verva); runs started on the Mac stay on the Mac (PO, 2026-12-16).
- **FR-004**: The rendered CV PDF is viewable in the app; DOCX and PDF are downloadable. No cover letter in this spec.
- **FR-005**: Every generation is stored as an immutable version with its files, trigger and master CV version (FR-006 of spec 052); exactly one version can be approved.
- **FR-006**: Approval moves the job to `ready` through the existing transition graph; abort or failure leaves it in `queued`.
- **FR-007**: Documents are user space (Constitution X): readable only by their owner, tailnet only, never written to logs (ids, sizes, versions only).
- **FR-008**: Publishing to the Nextcloud "Job applications" folder continues as today (spec 029), so the PO keeps his files there.
- **FR-009**: Screens follow the design system and need approved mockups before implementation; actions sit behind `web_actions_enabled`.
- **FR-010**: Deterministic structure, LLM prose only (Constitution IV): the agent's decisions are shown, the PO decides at each gate; nothing is sent to an employer by the app.
- **FR-011**: The contact details (name, email, links, the Swiss and French contact blocks) and the photo used on the CV are **user-space data in the database**, served to the agent by the API like the master CV (spec 052). The render harness is generic and committed: it holds no personal strings and reads them at render time. No personal data lives on disk outside the database and the data volume. A test keeps personal strings out of the repository.

### Key Entities
- **CV identity** (new, user space): contact details, the Swiss and French contact blocks, and the photo; versioned, one per user; imported once by a script run by the PO.
- **Application** (exists): one per user and job; gains its current preparation state and the approved version.
- **Preparation run**: one agent run (task + checkpoint thread) for an application; step, gate payload, errors.
- **Document version**: files (PDF, DOCX, cover letter), trigger, master version, created at, approved flag.

## Success Criteria
- **SC-001**: From a job on the phone, Prepare to the analysis decision in under 2 minutes of the PO's time (agent time excluded) and no Mac terminal.
- **SC-002**: The PDF shown in the app and the downloaded PDF are byte-identical to the file published to Nextcloud for the approved version.
- **SC-003**: A run answered in the app and a run answered in the CLI produce the same result for the same inputs (parity test with the LLM stubbed).
- **SC-004**: 0 documents or gate texts in logs (sentinel test, as spec 052).
- **SC-005**: Zero failing accessibility audits on the new screens (light/dark, mobile/desktop).
- **SC-006**: Nightly run, tracker smoke, parity and FELFEL/Lausanne stay green.

## Out of scope (later R2 specs)
- Lifecycle timeline editing, "add past event", interviews with people (UC5 beyond today's single-job actions).
- Month-end batch update (UC6).
- Chat with the CV agent (UC4, R3).
- **Cover letter flow (next spec)**: an independent flow, started from the application page or from the prompt after CV approval. A **master cover letter** (template, editable like the master CV) plus the approved CV and the job ad feed a **cover letter agent, which does not exist yet**; then the same review loop as the CV (PDF, revise with notes, approve, download).
- Sending applications to employers from the app.
- Editing the CV identity in the web app (054 ships an import script; an editor is a later spec).
- Master CV import for new users (Trello, Multi-user).

## Clarifications

### Session 2026-12-15 (PO, in claude.ai)
- Q: Scope of this spec? → A: Prepare + Application workspace only. Timeline editing and the month-end batch are later specs.
- Q: Usage? → A: Occasional, a few targeted applications a month.
- Q: CV preview? → A: The rendered PDF.
- Q: Plain Regenerate? → A: No. A new version only comes from "reject with revision notes" (US3).
- Q: Cover letter? → A: First "a switch at the analysis step", then "offered after approval"; final (PO canvas comment, 2026-12-15): **an independent cover letter flow** with its own agent (to build) and a master cover letter as template, started from the application page or from a prompt after CV approval. Its own spec after 054. 054 has no cover letter entry point at all (PO, canvas, 2026-12-15): the offer after approval and the letter in Documents are drawn in the canvas "Future release" row. Most jobs need none.
- Mockups approved 2026-12-15: see `mockups/README.md`.
- Q: Keep the analysis decision screen (CLI gate 1) in the app? → A: No. Prepare opens a sheet with optional directions for the agent; the run goes straight to the CV and stops early only when title/company is missing or the contact-profile rule is unsure. The agent's choices from the master CV are shown at approval ("What changed" tab).
- Q: Upload a hand-edited DOCX as a version? → A: Not now; hand edits stay outside the app, as today.
- Q: Notification when a run waits for a decision? → A: Applications list only: a "Needs you" badge in Applications › To prepare. No email.

### Session 2026-12-16 (PO, after the cto review of the plan)
- Q: The repo is public: where does personal data live? → A: In the database. Contact profiles (Swiss/French) and the photo become user-space data served by the API; the render harness becomes generic and is committed; no `/opt/cv-pipeline` host mount. The repo stays public; a guard test against personal strings stays.
- Q: PDF preview? → A: Page images rendered on the server (`pdftoppm`, PNG per page, cached per version); no pdf.js. Download keeps the exact PDF.
- Q: FR-003 and the CLI? → A: A run started in the app is answered from the CLI via `docker compose exec cv-runner`.

## Decided in the plan review
- Where the agent and the renderer run: in a container on verva (`cv-runner`), decided by a first spike (go/no-go) before any product code.
