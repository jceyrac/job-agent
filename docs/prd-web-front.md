# PRD — `web/` front (Phase D, roadmap steps 8–10)

> Status: **draft v0.1 — 2026-12-01**, written by the builder team (orchestrator + pm-twin, with cto and ux-lead notes).
> Not a spec. This sets the product frame; each release below becomes its own SpecKit spec (`specs/0XX-web-*`) with an approved mockup.
> Anything stated on Jean Claude's behalf is marked **[PROPOSED — PO to confirm]**. The constitution wins on any conflict.
>
> Sources read: `docs/roadmap-api.md`, `.specify/memory/constitution.md` v2.1.1, `tracker.py` + `tracker_views/*` (11 pages, 4,710 lines),
> `api/routers/*` (34 routes), `core/tasks.py`, `core/storage.py` (`VALID_STATUSES`), specs 029, 030, 036/036b, 041–045.

---

## 1. Problem

job_agent works, but its only human interface is a desktop-shaped Streamlit app reached over Tailscale. In practice:

1. **Applying from the phone is painful.** Streamlit is not responsive; the sidebar-and-filters layout, the full-page reruns and the small hit targets make triage and "prepare → apply" a laptop-only job.
2. **The application lives in pieces.** The status sits on the job, the CV and cover letter sit in `job_applications` and on disk, lifecycle events in `status_history`, interactions on contacts. No single screen holds "my application to X".
3. **Revising a CV is a terminal or chat-transcript workflow.** The cv_agent (LangGraph, HITL `interrupt()`) has no UI. Revisions go through Claude conversations (spec 036/036b).
4. **The same job shows up several times** (LinkedIn + Indeed + company ATS), and descriptions are one unstructured blob.
5. **Month-end batch updates are slow.** Statuses are updated in bulk with backdated lifecycle dates, one job at a time.
6. **Streamlit blocks phase D and step 10.** The API is done (phase C). The front is the last thing coupling the product to Streamlit.

## 2. Goal and vision

A mobile-first, responsive web client of the `/v1` API that covers **every job_agent use case**, built around the **Application** as the unit of work, and that fully replaces Streamlit (step 10).

> *"Open the app on my phone, see what's new and worth it, prepare an application, fix the CV by talking to the agent, apply, and keep the whole history in one place."*

## 3. Users

| User | Now / later | Notes |
|---|---|---|
| **Jean Claude** (primary) | Now | Senior PM, intense European search. Mac + iPhone. Daily triage, applies several times a week, batch status update at month end. |
| Other job seekers | Later (not built) | The front keeps the `user_id` seam (Principle III/X) and never assumes a single user in its URLs or state; no auth or onboarding work for them in this PRD. |

## 4. Use cases (the core of this PRD)

Priority: **P0** = needed to use web/ daily instead of Streamlit · **P1** = needed before step 10 · **P2** = can ship after parity, or be dropped.
"Today" = what Streamlit or the API does now. "Gap" = missing API or domain surface (owner spec to be named by cto).

### UC1 — Triage the feed (P0, mobile-critical)
*As Jean Claude, on my phone, I scan new scored jobs and decide quickly: skip, save for later, or prepare.*
- Feed sorted by score, grouped 🔥 9–10 / ⭐ 7–8 / 👀 5–6, unscored shown without degradation (Principle IX).
- Card: title, company, score + one-line reason, badges (work mode, geo zone, company size, contract type), location, age, source count.
- Swipe or one-tap actions: archive (with note), queue/prepare, open.
- Filters (saved in the URL, not the DB): status, score min, posted/scraped within, work mode, geo zone, country, company size, sector, language, contract type, source, monitored companies only.
- Today: `jobs.py` (list/table views, 13 filters) + `GET /v1/me/feed`. Gap: archive-with-note in one call is fine via `PUT /status`; none blocking.

### UC2 — Read a job (P0)
*I open a job and understand it in 30 seconds.*
- Header: title, company (link to UC6), score, reason, summary, badges, status.
- **Structured sections** (role, responsibilities, requirements, nice-to-have, benefits, about company) with the raw description as fallback.
- **All sources** for the same job (one job, several links).
- My notes, my reason (override), contacts from this posting, lifecycle timeline.
- Today: `job_detail.py` + `GET /v1/me/jobs/{id}`. **Gaps:** cross-source dedup and structured sections don't exist in the domain → separate catalogue specs (they change ingestion/extraction, not the front). The front must render "1 source, raw description" until then.

### UC3 — Prepare an application (P0) → the **Application** object
*I press "Prepare" and get a workspace with a tailored CV and cover letter.*
- "Prepare" creates the Application (status `queued`), starts the cv_agent as a task, shows progress (SSE), lands on `ready`.
- Application workspace: job summary, **CV preview**, **cover letter preview** (Markdown rendering), analysis, contact profile used (Swiss vs French rule, spec 038), downloads (DOCX/PDF), version history.
- Approve / regenerate / abandon are UI buttons (Principle IV).
- Today: `PUT /v1/me/jobs/{id}/status` returns `JobPrepare`; `PUT /application` stores documents; agent runs via API (spec 044). **Gaps:** a `cv` task type in `core/tasks.py` (today only scrape/scrape_monitored/extract/score/score_job), document download endpoints, document versions.

### UC4 — Revise the CV or letter by chatting with the agent (P1, roadmap step 9)
*In the Application workspace I click a CV section or a letter paragraph, write what to change, and see the revised version.*
- Split view (desktop) / tabbed view (mobile): preview ↔ chat ↔ revisions.
- **The edit target is picked in the UI** (click a section/paragraph); the LLM never routes (Principle IV, roadmap "cible déterministe").
- Streaming answer, diff of the revised block, accept / reject per revision, history.
- Respects "select, don't write" (036b): master content selected verbatim, the LLM writes the title/profile and the targeted prose only.
- **Gaps:** `cv-sessions` resource + SSE streaming, targeted-edit node in the graph, checkpointer location + backup (roadmap open points).

### UC5 — Apply and track the lifecycle (P0)
*I mark the application as sent, then log interviews, the offer or the rejection, with correct dates.*
- Statuses: `new → queued → ready → applied → interviewing → offer`, plus `rejected`, `withdrawn`, `archived` (note required), `expired`.
- Timeline of lifecycle events, **each date editable**, "add past event" (never the click date by default when backdating).
- Interviews as events with date, type, people (links to contacts), notes.
- Today: `job_detail.py` timeline (spec 030) + `POST/PATCH/DELETE /events`. Gap: none for single-job.

### UC6 — Month-end batch update (P0)
*Once a month I go through all my open applications and update them in one sitting.*
- "Open applications" list (applied / interviewing / offer), multi-select, set status + one date for the selection, per-row date override, one undo.
- Target: 20 updates in < 5 minutes on desktop.
- **Gap:** no batch endpoint (`PUT /status` is per job). Front can loop over the API for V1; a batch endpoint is a cto call (atomicity, `status_history` noise).

### UC7 — Companies (P1)
*I follow target companies: monitor their careers page, track my relationship, read research.*
- List with filters (status, monitored, size, sector, ATS), bulk status change, add company.
- Company page: facts (catalogue), my relationship status + notes (user space), monitoring on/off, research results + "research now", jobs, contacts, interactions.
- Today: `companies.py`, `company_detail.py`, `GET/PATCH /me/companies`, `PATCH /companies/{id}` (catalogue). **Gaps:** create company, `research` task type, monitoring toggle if not covered by `PATCH /me/companies`.

### UC8 — Contacts and interactions (P1)
*I keep track of recruiters and people I talked to.*
- List, filters, add, verify / unverify / "no longer at company", interactions log, notes.
- Today: `contacts.py`, `contact_detail.py`, `/me/contacts*`, interactions endpoints. Gap: bulk verify (loop for V1).

### UC9 — Profile and search preferences (P1)
*I adjust what I'm looking for and the scoring context, without touching code (Principle II prose path).*
- Profile editor (role, locations/residence-relocation model, work modes per geography, company sizes, industries, languages, exclusions, scoring context prose), set active profile.
- First-run onboarding (create the profile from guided questions; scoring optional, Principle IX).
- Today: `settings.py` Profile Editor, `onboarding.py`, `PUT /me/profiles/{id}`, `PUT /me/active-profile`. Gap: onboarding generation (LLM) must go through a task.

### UC10 — Operate the pipeline (P1)
*I start a scrape, a monitoring run, scoring or re-extraction, follow it and stop it.*
- Run buttons, live progress (SSE), cancel, task history, last nightly run status.
- Platform settings that are *user-editable today*: freshness window, DB retention, CV path, API keys. **[PROPOSED — PO to confirm]** keys and CV path leave the UI (env only, Principle VII); freshness and retention stay as admin settings.
- Today: `settings.py` Run + `task_progress.py`, `/v1/tasks*`. Gaps: config endpoints; pipeline health (runs) endpoint.

### UC11 — Learn from my search (P2)
*I see what my decisions say about my preferences and improve the scoring context.*
- Preferences report, feedback loop: full analysis, suggested context update (prose, to accept or reject), action items.
- Today: `preferences.py`. Gap: no API; needs task types. **[PROPOSED]** P2, ship after parity.

### UC12 — Applications report (P1)
*I export a log of my applications for a given period, e.g. as proof of job search for an unemployment office.*
- Period picker, preview, list of applications missing an application date, CSV/PDF download.
- Today: `reports.py` (spec 008), `fill_orp_pdf.py`. Gap: report endpoint.

### UC13 — Overview / dashboard (P2)
*Due today, last 7 days, stale (>14 d), pipeline counts, hot jobs.*
- Today: `dashboard.py`, `GET /me/dashboard`. **[PROPOSED]** Not a landing page. The landing is the feed (UC1); "due today / stale" live at the top of Applications, with a count badge on the Applications tab (decided on the mockup, 2026-12-03).

## 5. Information architecture

Mobile bottom nav (4 items) / desktop left rail:

```
Feed (UC1)  ·  Applications (UC3–UC6)  ·  Network (Companies UC7 + Contacts UC8)  ·  More
                                                                                   ├ Profile (UC9)
                                                                                   ├ Pipeline (UC10)
                                                                                   ├ Insights (UC11, UC13)
                                                                                   └ Reports (UC12)
Job /jobs/:id (UC2) → "Prepare" → Application /applications/:id (UC3, UC4, UC5)
```

Applications = the work queue: tabs *Preparing (queued/ready) · Sent (applied) · In process (interviewing/offer) · Closed*. The batch mode (UC6) is a selection mode on this list.

## 6. Non-functional requirements

| Area | Requirement |
|---|---|
| Mobile-first | Designed at 375 px first; every P0 flow completes on iPhone one-handed; touch targets ≥ 44 px. |
| Performance | Feed first paint < 1.5 s on the tailnet; status change optimistic, < 300 ms perceived. |
| Accessibility | WCAG 2.2 AA (contrast, focus, keyboard, labels). |
| Long work | Never wait on HTTP for LLM work: tasks + SSE; graceful reconnection; clear error copy. |
| Security | Tailnet-only (Principle VII); scoped token, least privilege; no secret in the bundle or in localStorage in clear **[cto to choose the mechanism]**; foundations allow a public domain later (`docs/api-exposure.md`). |
| Data ownership | The front only calls `/v1`; no direct DB, no business logic duplicated (status rules, contact-profile rule stay server-side). |
| Language | UI in English **[PROPOSED]**; content as stored (FR/EN/DE jobs). |
| Migration | Streamlit remains the reference per page until parity (roadmap step 8); a page is switched over only after its parity checklist is green; step 10 removes Streamlit. |

## 7. Release plan (each release = one spec + mockup approved by Jean Claude)

| Release | Content | Use cases | Depends on |
|---|---|---|---|
| **R0 — Foundation + read-only Feed** (spec 046) | Stack, Tailscale sign-in, design tokens, app shell, home-screen install, read-only Feed (score chips, infinite scroll) and job view | UC1, UC2 read-only | D1, D2 decided |
| **R1 — Triage** | Status changes (archive, prepare), notes, full filter sheet, search | UC1, UC2, UC5 single job | R0 |
| **R2 — Applications** | Application workspace, Prepare via task, previews, downloads, lifecycle timeline, batch mode | UC3, UC5, UC6 | `cv` task type, download endpoints |
| **R3 — CV chat** (step 9) | cv-sessions, targeted edits, revisions | UC4 | cv-sessions spec, checkpointer backup |
| **R4 — Network** | Companies, contacts, interactions | UC7, UC8 | research task, company create |
| **R5 — Settings & ops** | Profile, onboarding, pipeline runs, platform settings | UC9, UC10 | config endpoints |
| **R6 — Reports & insights** | Applications report, preferences | UC11–13 | report/analysis endpoints |
| **Step 10** | Remove Streamlit, contract old columns | — | parity on all pages |

Parallel catalogue work (not front specs): **cross-source dedup** and **structured job sections**. R1 must render correctly before and after them.

## 8. Success metrics

- **Adoption:** within 2 weeks of R2, ≥ 90 % of status changes and 100 % of "Prepare" actions come from `web/` (from `status_history` / API write log by client token).
- **Mobile:** at least one application prepared and sent end-to-end from the phone per week.
- **Speed:** triage of 20 feed cards < 3 min on phone; month-end batch of 20 updates < 5 min.
- **CV revision:** median revision round-trip (request → accepted) < 60 s, without leaving the app.
- **Parity:** 100 % of the parity checklist items green before step 10; zero Streamlit visits for 14 days before removal.

## 9. Non-goals

- Multi-user: sign-up, auth for other people, per-user LLM keys (Principle III: seam only).
- Public exposure of the API or the front (tailnet-only for now).
- Native iOS/Android app, push notifications, offline mode **[PROPOSED]** (an installable PWA is in scope only if R0 says it's free).
- LLM-routed actions or a free-form "do anything" assistant; chat is scoped to one Application and one target.
- Drag-and-drop kanban.
- New features in Streamlit, or polishing Streamlit pages scheduled for removal.
- Auto-submitting applications to job sites (apply_agent V2 stays a separate decision).
- Scraper management UI (ingestion scope stays a platform parameter edited by `scripts/ingestion_scope.py`, Principle I).

## 10. Risks

| Risk | Mitigation |
|---|---|
| Front work stalls on missing API surface (≈10 gaps above) | cto maps each gap to an owning spec before R1; front releases are ordered by API readiness. |
| Two UIs drift during migration | Per-page cutover with parity checklists; no new Streamlit features. |
| Step 9 is the costliest piece (graph node + sessions + streaming) | Ship R2 first: the Application workspace already gives value with "regenerate" before chat exists. |
| Token handling in a mobile browser | Decide in R0 (D2), with the public-domain path in mind. |
| Scope creep (dedup, insights, dashboard) | Dedup/sections are catalogue specs; insights/dashboard are P2 and droppable. |
| Schema deploys at month end | Release calendar avoids the last 5 days of the month (Principle XI). |

## 11. Decisions needed from Jean Claude

| # | Question | Options | Recommendation |
|---|---|---|---|
| D1 | Stack for `web/` | React + Vite + TypeScript · SvelteKit · HTMX on FastAPI | **Decided (PO, 2026-12-03): React + Vite + TypeScript.** |
| D2 | Auth from the phone | Token pasted once and kept in a secure cookie set by a small login endpoint · Tailscale identity headers (`tailscale serve`) · both | **Decided (PO, 2026-12-03): Tailscale identity + server-side session cookie** (spec 046). |
| D3 | Application object | Extend `job_applications` (1 per job) · new `applications` table (allows several attempts per job, documents versioned) | New table only if re-applying to the same job is a real case; otherwise extend. cto + data-model spec. |
| D4 | Landing page | Feed · Applications · Dashboard | Feed. "Due / stale" go to Applications plus a tab badge (PO, 2026-12-03). |
| D5 | Batch update | Loop over the per-job API · new batch endpoint | Batch endpoint (one transaction, one undo). |
| D6 | Applications report | Generic CSV/PDF in web/ + country-specific forms as optional export templates | **Decided (PO, 2026-12-03): generic "Applications report"; the Swiss ORP PDF form becomes one optional template (today `fill_orp_pdf.py`).** |
| D7 | Design tooling | Claude Design + Figma MCP · v0 / Lovable for prototypes · hand-written HTML mockups | Use one AI design tool for R1 mockups (learning goal), keep HTML mockups in `specs/0XX/mockups/` as the approved source. |
| D8 | Keys/CV path in the UI | Keep · move to env only | Env only (Principle VII). |

---

### [cto] notes (summary)
- Missing API surface to assign to specs before R1: `cv` task type + document download/versions (R2), batch status (R2), `cv-sessions` + SSE + checkpointer backup (R3), company create + `research` task (R4), config + runs/health endpoints (R5), report/analysis endpoints (R6).
- The front is a static build served by its own compose service behind the same tailnet HTTPS (`verva.taild1340b.ts.net`), not on :443 (nginx owns it).
- Add a guard test: no business rule in `web/` that exists in `core/` (status transitions, contact-profile rule, score buckets come from the API).

### [ux-lead] notes (summary)
- Parity inventory per page is the first artefact of each release spec (11 Streamlit pages; `settings.py` 609 lines and `onboarding.py` 650 lines are the largest).
- Every mockup ships mobile + desktop and the states: empty, loading, task running, task failed, long text, 200+ items.
- Before R1, measure the baseline: time to triage 20 jobs and to do a month-end batch in Streamlit, so the success metrics have a "before".
