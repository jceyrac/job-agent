# job_agent web front — Stitch prompts

Derived from `docs/prd-web-front.md` (UC1–UC12). Mockups produced with these prompts are exploration only; the approved mockup of each release still lands in `specs/0XX/mockups/`.

How to use:
1. Paste **Prompt 0** first (or put it in the project's DESIGN.md). It sets the app, the style and the navigation for every screen.
2. Then paste Prompts 1 → 7 **one at a time**, in the same Stitch project, with "App" (mobile) selected unless the prompt says desktop.
3. After each batch, select all screens and ask: *"Make the header, bottom navigation, colors, fonts and spacing identical across all selected screens."*
4. Iterate with one change per prompt (e.g. "Make the score badge larger and move it to the left of the title").

---

## Prompt 0 — App brief and design system

```
Design a mobile-first web app called "job_agent", a personal job-search cockpit for a senior product manager looking for jobs in Europe. The app collects job postings from many job sites, scores each job from 1 to 10 for fit, and helps the user prepare tailored CVs and cover letters with an AI agent, apply, and track each application until offer or rejection.

Primary device: iPhone (390 px wide), used one-handed. Must also work on a desktop browser with a left navigation rail instead of the bottom bar.

Style: calm, focused productivity tool, like Linear or Things. Clean white background with a dark-mode variant, one accent color (deep indigo), neutral greys, generous whitespace but information-dense cards. Font: Inter. Rounded corners 12 px, subtle borders instead of heavy shadows. Touch targets at least 44 px. WCAG AA contrast.

Score colors used everywhere:
- 9–10 "Hot": red-orange badge with a flame icon
- 7–8 "Solid": amber badge with a star icon
- 5–6 "Maybe": grey badge with an eye icon
- Unscored: outlined grey badge with a dash

Small pill badges for job attributes: work mode (Remote / Hybrid / On-site), zone (Europe / Global remote / US only), company size (Startup / Scale-up / SME / Large), contract (Permanent / Freelance / Contract).

Application statuses with colors: New, Queued, Ready, Applied, Interviewing, Offer (green), Rejected (red), Withdrawn, Archived, Expired (greys).

Bottom navigation with 4 tabs: Feed, Applications, Network, More.
No marketing pages, no login screen.
```

---

## Prompt 1 — Feed (2 screens)

```
Using the job_agent style, design two mobile screens.

Screen 1 — Feed (home). Header "Feed" with a filter icon and a search icon. Under the header a thin banner: "2 follow-ups due · 3 applications stale > 14 days". Then horizontal chips: "All 42", "Hot 16", "Solid 8", "Maybe 18". Below, a vertical list of job cards grouped by score section ("Hot", "Solid", "Maybe"). Each card shows: score badge (e.g. 9), job title "Senior Product Manager, DeFi", company "Northlake Finance" with a small logo, location "Zurich · Hybrid", attribute pills (Hybrid, Europe, Scale-up, Permanent), a one-line AI reason in grey ("Strong match: DeFi protocol PM, Swiss-based, API product"), posted "3 d ago", and "3 sources". Each card has two quick actions on the right: "Archive" (icon) and a primary "Prepare" button. Show that cards can be swiped left to archive and right to prepare.

Screen 2 — Filters bottom sheet over the feed. Sections: Status (multi-select chips), Minimum score (slider 1–10, set to 5), Posted within (24 h / 7 d / 30 d), Work mode, Zone, Country, Company size, Sector, Language, Contract type, Source, toggle "Monitored companies only". Sticky footer with "Reset" and "Show 42 jobs".
```

## Prompt 2 — Job detail (2 screens)

```
Using the job_agent style, design the job detail page on mobile, as 2 screens (top and scrolled).

Screen 1 — top: back arrow, overflow menu. Large title "Senior Product Manager, DeFi", company "Northlake Finance" (tappable), location "Zurich · Hybrid", score badge 9 "Hot" with the AI reason in a soft card: "Strong match: DeFi protocol PM, Swiss-based, API product. Gap: no Rust requirement met." Attribute pills. A row "Seen on: LinkedIn · Indeed · Greenhouse" as small link chips. Current status pill "New" with a dropdown. Sticky bottom bar: secondary "Archive", primary "Prepare application".

Screen 2 — scrolled: collapsible structured sections "The role", "Responsibilities", "Requirements", "Nice to have", "Benefits", "About the company", each with short bullet lists; then "My notes" text field, "Contacts from this posting" (one recruiter row with name, title, LinkedIn icon), and an "Activity" timeline (Scraped 3 Nov, Scored 3 Nov).
```

## Prompt 3 — Application workspace (3 screens)

```
Using the job_agent style, design the Application workspace on mobile, opened after the user taps "Prepare application". The Application groups the CV, cover letter, interviews and tracking for one job.

Screen 1 — Preparing: header with job title and company, status pill "Queued". A progress card "AI agent is preparing your application" with steps and checkmarks: "Analyzing job ✓", "Selecting CV content ✓", "Writing profile and title…", "Writing cover letter", "Quality review". A "Cancel" text button. Note: "You can leave this page; we'll keep working."

Screen 2 — Ready: status pill "Ready". Segmented tabs "CV · Cover letter · Analysis · Timeline". The CV tab shows a clean document preview of a one-page CV (name, headline, profile paragraph, experience sections) with a small "Version 2" selector. Floating button "Revise with agent" (chat icon). Bottom bar: "Download PDF", "Download DOCX", primary "Mark as applied".

Screen 3 — Desktop version of the same Application (1440 px): left nav rail, a split view with the CV preview in the center and a right panel with job summary, status, contact profile used ("Swiss contact details"), and the timeline.
```

## Prompt 4 — Chat with the CV agent (2 screens)

```
Using the job_agent style, design the "Revise with agent" experience. The user first taps a section of the CV or a paragraph of the cover letter to select it, then writes what to change. The agent only edits the selected block.

Screen 1 — Mobile: top half shows the CV preview with one section ("Profile") highlighted with an indigo outline and a label "Editing: Profile". Bottom half is a chat: user message "Make it more about API platforms and less about crypto", agent reply streaming, then a revision card showing the before/after text with removed words struck through in red and added words in green, and two buttons "Accept" and "Reject". Input field at the bottom with placeholder "Describe the change to Profile…" and a chip showing the selected target that can be cleared.

Screen 2 — Desktop: three columns. Left: document preview with selectable sections (hover outline). Middle: chat thread for this application. Right: "Revisions" history list (Rev 3 accepted, Rev 2 rejected, Rev 1 accepted) with timestamps and a "Restore" action.
```

## Prompt 5 — Applications list, batch update, timeline (3 screens)

```
Using the job_agent style, design the Applications tab on mobile.

Screen 1 — Applications list: header "Applications", segmented control "Preparing 3 · Sent 12 · In process 4 · Closed 27". Rows show company logo, role, status pill, "Applied 12 Nov", and the next step in grey ("Follow up due today" in amber). A "Select" button in the header.

Screen 2 — Batch mode (month-end update): the same list with checkboxes, 6 rows selected, sticky bottom panel "6 selected": "Set status" dropdown (Rejected), "Date" picker (28 Nov 2026) with helper text "Used for all selected; you can override per row", and a primary "Update 6 applications" button. Each selected row shows a small editable date.

Screen 3 — Timeline sheet for one application: vertical timeline "Applied 12 Nov", "Recruiter call 19 Nov (with Anna Keller)", "Interview — hiring manager 26 Nov", each event with an edit pencil. Button "+ Add past event" opening fields: event type, date (defaults empty, not today), people, notes.
```

## Prompt 6 — Network: companies and contacts (3 screens)

```
Using the job_agent style, design the Network tab on mobile with a top toggle "Companies · Contacts".

Screen 1 — Companies list: search, filter chips (Status, Monitored, Size, Sector), rows with logo, name, sector, size pill, my relationship status pill ("Target", "In process", "Not interested"), a radar icon when the careers page is monitored, and "4 open jobs".

Screen 2 — Company page: logo, name, website, size, sector, ATS ("Greenhouse"). Card "My relationship" with status dropdown and notes. Card "Monitoring" with a toggle "Watch careers page" and "Last checked 2 h ago". Card "Research" with a short AI summary and a "Research again" button. Tabs "Jobs · Contacts · Interactions".

Screen 3 — Contact page: name, role, company, channels (email, LinkedIn, phone) with a "Verified" badge, actions "Mark unverified" and "No longer at company", "Interactions" list (LinkedIn message 14 Nov, Call 19 Nov) with "+ Log interaction", and a notes field.
```

## Prompt 7 — More: profile, pipeline, reports (3 screens)

```
Using the job_agent style, design 3 screens under the "More" tab on mobile.

Screen 1 — Search profile: sections Role (target titles as chips, seniority), Location (home base "Lausanne", willing to relocate toggle, allowed zones per work mode), Company (sizes, industries), Languages, Hard exclusions (chips like "Junior", "Intern"), and a large text area "Scoring context" explaining in plain words what a good job looks like. Sticky "Save — applies to the next scoring run".

Screen 2 — Pipeline: cards for "Scrape all sources", "Check monitored companies", "Score new jobs (14 unscored)", "Re-extract fields", each with a "Run" button. One running task with a live progress bar "Scoring 8/14", log lines and a "Cancel" button. Below, "Last nightly run: 02:00, 78 jobs fetched, 41 scored ≥ 5, OK".

Screen 3 — Reports: "Applications report" with a period picker (month), a preview table (date, company, role, channel, status), a warning card "2 applications are missing an application date — fix", and buttons "Download CSV" and "Download PDF form".
```
