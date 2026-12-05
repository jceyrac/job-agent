---
feature: 046-web-foundation
agent: ux-lead
stage: ui
verdict: changes-requested
confidence: high
skills_used: [team-protocol, speckit-checklist (UX requirement checks), anthropic-skills:frontend-design (visual direction)]
---
# UX review — AI Studio prototype (`jceyrac/job-agent-prototype`, commit 1f036da)

## Summary
The prototype is a strong **visual and flow reference**: the IA (Feed · Applications · Network · More), the card anatomy, the Application workspace and the revise-with-agent split view all match the PRD (`docs/prd-web-front.md`). But it is roughly **3× the surface we need**: 12,958 lines, 18 views and modals, 222 buttons, a dozen invented data fields and several features that contradict the constitution. Recommendation: keep the IA and the visual language, cut about half the controls, and rebuild from the simplified screens on the Design canvas (link in `../mockups/README.md`), not from the prototype code.

## Method
Inventory of every component (visible strings, buttons, inputs) and of `src/types.ts` against the PRD use cases (UC1–UC13), the `/v1` API (`api/openapi.json`) and the constitution. Rule applied to each element: **keep** if it serves a PRD use case and has data behind it · **simplify** if the need is real but the treatment is heavy · **cut** if there's no use case, no data, or it breaks a principle.

## Findings — blocking (must not reach `web/`)
1. **Invented data presented as fact.** Fields with no source in job_agent: `compensationRange`/"Est. Package", `equityLabel`, `fundingStage`, `investorsSummary`, `applicantsCount`, "High Confidence (94%)", "Top 3% percentile fit", "Model v4.2", "ATS Parse Score", `atsMatchPct`, "Verified Peer Data", `matchDelta` "+0.2 (9.7/10)". On a decision tool, fake precision is worse than no data. **Cut all.** (Principle IV, PRD §6 data ownership)
2. **LLM producing structured control data.** `server.ts` asks Gemini for JSON incl. `matchDelta` and summaries that drive UI state; the CV chat offers "tone presets" and free routing. Contradicts Principle IV and 036b "select, don't write". The revise flow must be: UI picks the target block → server task → prose diff → Accept/Reject. **Drop `server.ts` entirely**; the front only calls `/v1`.
3. **Automatic LLM spending.** "Auto-prepare Hot Matches (≥ 9.0)" would run the cv_agent on every hot job. Against "fewest tokens for the best result". **Cut.**
4. **Contrast.** Hot badge `#EA580C` on `#FFEDD5` = **3.1:1** (AA needs 4.5:1). Fixed in the new tokens (`#9A3412`, 6.4:1).
5. **Privacy/egress.** Google Fonts + Material Symbols loaded from Google's CDN, Gemini SDK in the bundle. Self-host the font, use one icon set bundled at build time (lucide), no third-party calls from the browser (Principle VII).

## Findings — should-fix (simplifications by screen)

| Screen | Keep | Simplify | Cut |
|---|---|---|---|
| **Shell** | 4-tab bottom nav, left rail on desktop, back on stack screens | Header = title + 1 action max | Command palette (⌘K), notifications bell, "Track Job" global button, profile switcher with fake persona |
| **Feed** (UC1) | Score sections, card, swipe archive/prepare, search, filter sheet | Card: 4 rows max (title+score · company/location/age · pills · reason). No expand/collapse "card details" | "3 sources" in card (show on detail), salary row |
| **Filters** | All 11 filters from Streamlit (parity) | Group as: Fit (status, score, posted) · Where (mode, zone, country) · Company (size, sector, monitored) · Other (language, contract, source) — collapsed by default except Fit | "Applicant Tracking Source" label → "Source" |
| **Job detail** (UC2) | Score + reason (strong match / gap), sources, structured sections, notes, posting contact, status, sticky Archive / Prepare | Reason as one card (not 3 blocks). Activity log → link to timeline | Est. package, match index, confidence %, "Connect" button, "Save opportunity" (= status queued) |
| **Application workspace** (UC3) | Preparing progress (task + SSE), tabs CV · Letter · Timeline, PDF/DOCX download, "Revise with agent", Mark as applied, contact profile used (read-only) | Analysis = short text from cv_agent, inside the CV tab | ATS parse score, tone & syntax, "Adjust signals", match intelligence, package range, submission route, target gateway, contact dossier, live draft snippet, opportunity notes (notes live on the job) |
| **Revise with agent** (UC4) | Tap a block → target chip → instruction → diff card → Accept / Reject; revision history with Restore | Desktop: 2 columns (document · chat+history in tabs), not 3 | Tone presets, quick prompts, Compare, Fit to screen, tailoring audit metrics, model name banner |
| **Applications** (UC5–6) | Buckets, list, Select → batch status + one date + per-row override, timeline sheet with "Add past event" (date empty by default ✓) | 4 buckets labelled by status words: Preparing · Applied · Interviewing · Closed | "Automated cadence tracking 06:00", "Active Search · Q4" banner, Track (manual add) |
| **Network** (UC7–8) | Companies/Contacts toggle, filters, company relationship + notes, monitoring toggle, research summary + "Research again", contact channels, verified, interactions, notes | Company tabs Jobs · Contacts · Interactions → one scroll with 3 short sections | Bookmarks/stars, "Career Radar Engine" banner, contact Share/Favorite, funding/investors |
| **More** | Search profile, Pipeline, Reports entries | Search profile = plain sections (no "Step 01/06" wizard look); languages as simple multi-select | Master CV Studio, contact "persona" switch (rule is deterministic, spec 038), daily digest toggle, "Live AI Agent Engine", reset demo data |
| **Pipeline** (UC10) | Run buttons, one running task with progress + Cancel, last nightly run | Task card = name · progress · Cancel. Logs behind "Details" | Worker PID, telemetry.stdout, "Step batch", scheduled routines list |
| **Reports** (UC12) | Month picker, table, missing-date warning, CSV + PDF | — | "Verify transmission timestamps" modal, "Proof Valid" metric |
| **Modals** | Archive with reason (note required ✓), Timeline sheet | — | Track job modal (no use case; ingestion is the platform's job, Principle I) |

Net effect: **~222 → ~95 buttons**, **18 → 12 views and sheets**, no invented fields.

## Findings — nice-to-have
- Swipe actions need visible buttons too (discoverability, accessibility).
- One undo toast after archive and after batch update replaces most confirmation modals.
- Empty, loading, task-failed and long-text states are missing from the prototype; they are in the new component inventory.

## Needs PO decision
| Question | Options | Recommendation |
|---|---|---|
| Typeface | Inter (Stitch DESIGN.md) · Plus Jakarta Sans (prototype CSS) | **Decided (PO, 2026-12-03): Inter**, self-hosted. |
| Manual "Track job" (add a job by URL) | Cut · keep for later | **Decided (PO, 2026-12-03): deferred.** Not in R1–R2; later a small catalogue spec (`POST /v1/jobs` exists). |
| Direct text edit of CV | Cut · keep | **Decided (PO, 2026-12-03): keep.** Manual edits change only that application's CV and create a new version marked "edited by you"; the master CV is untouched unless you choose "also update master CV". |
| Command palette | Cut · R6 | **Decided (PO, 2026-12-03): cut**; search on Feed and Network covers it. |

## Hand-offs
- **cto:** confirm task type `cv`, `cv-sessions` + SSE, document download endpoints (R2/R3) — the simplified workspace assumes them.
- **pm-twin:** confirm the cut list above as non-goals in the R1/R2 specs.

## Skill proposals
none

---
## Post-implementation visual check: release B on staging (`594fe08`), 2026-12-05
verdict: **changes-requested** · Checked in the built-in browser at 375×812 (dark theme, following the app) against the approved canvas (`1796325083-d339` plus the 2026-12-03 Feed comment).

### Functional bugs (spec)
- **U1: the Feed lists jobs already acted on.** The first row (Sygnum, "Product Manager – Tokenization") opens as **rejected**. FR-016 and the 2026-12-03 decision say the Feed shows only jobs **not yet acted on** (status `new`). Pass the status filter to `/v1/me/feed`.
- **U2: the job page loses the score.** The same job shows 8 in the Feed and the unscored badge ("—") on its page. The job view reads the wrong field or profile.
- **U3: the job page has no score reason.** FR-018 requires the score with its reason (strong match / gap), as one card under the title (mockup *Job detail*).
- **U4: "Open in Streamlit" link missing** (FR-018). Only "original posting" is shown. Keep both.
- **U5: escaped Markdown in the description:** `institutional\-grade`, `crypto\-native`. Render the description as Markdown (sanitised), or unescape it.

### Design deviations
- **U6: Feed rows are cards, not the compact list.** The approved Feed (PO comment, 2026-12-03) is one flat list of ~60 px rows: score badge, title on **one line** (ellipsis), "company · location · work mode" on one line, age right-aligned, no card borders or gaps. Today about 4 jobs fit per screen; the target is about 10. Use the design system's **JobRow**.
- **U7: "unknown" is shown as a value** in the Feed meta ("Zurich, Switzerland · unknown") and twice in the job attributes. The design rule is that missing values are omitted, never shown as "Unknown".
- **U8: attribute pills show raw values** (`europe`, `large`, `english`, location as a pill). Use display labels (Europe, Large, English) in the mockup order (work mode, zone, size, contract), with location in the meta line under the title, not as a pill.
- **U9: Feed header.** "Hi, Jean Claude" takes the title slot. The mockup has the title **Feed**, plus the count line ("3,201 jobs · score, then newest"). Show the signed-in name in More instead. The chips should carry their ranges (Hot 9–10, Solid 7–8, Maybe 5–6).

### Good
- Signed-in shell, bottom nav with the active state, score badges (solid in amber with a star), dark theme from the tokens, deep link `/jobs/:id`, readable description width.

### Not checked
- Light theme, desktop left rail at 1440 px, infinite-scroll loading row, empty state, keyboard focus. Check these with U1–U9 on the next pass.
- Noted for the product, not R0: the same Tether job appears twice from two sources (cross-source dedup is a planned catalogue spec).

### Second pass: staging `c779c05`, 2026-12-05 (mobile light, job page, desktop 1440): **approve, with V1 to fix**
- U1–U9 all fixed: Feed shows status `new` only (2,279 jobs); compact rows (~10 per screen); "Feed" title plus count; chips carry their ranges; job page score matches the Feed (7); "Why this score" card; labelled pills in the mockup order; Markdown description; "Open in Streamlit →" present (`ref_32`, links to `…:8501/job_detail?id=…`). Light theme renders correctly.
- **V1 (fix before prod): the job page shows a "new" status pill.** The PO decided on 2026-12-03 (canvas comment) that a status pill appears only once a job has moved past `new`. Hide it for `new`.
- **V2 (minor, can wait for R1): at 1440 px the Feed rows stretch the full width**, with the age about 1,000 px from the title. Cap the list at the DESIGN.md content width (`max-width: 960px`) until the R1 list/detail split.
- Left rail present at 1440 px. Infinite-scroll loading row, empty state and keyboard focus are left to T027 (accessibility pass) and T028 (validation).
