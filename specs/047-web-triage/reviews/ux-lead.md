# ux-lead — 047 filter sheet on staging (`a5015d0`), 2026-12-05

Input: PO screenshot of the filter sheet (desktop, dark) and feedback "it takes too much space; use more compact components when there are many entries".

## Findings

- **X1 — Long facets as chips don't scale.** Country has ~50 values, so the sheet becomes a wall of chips; sector and source will be the same. Chips work for short facets only.
- **X2 — Facet counts aren't scoped to the Feed.** Zone counts add up to ~3,100 and "Europe · 2404" alone exceeds the ~2,200 `new` jobs. The sheet calls `/feed/facets` without the Feed's `status=new` (and current `min_score` chip), so counts include archived and applied jobs (cto S2 / FR-020). Pass the same status and score as the Feed, and the other active filters (standard counts).
- **X3 — Raw values leak as labels.** `apac`, `latam`, `us_only` show as-is while other zones are labelled ("Global remote", "Russia / CIS"). FR-019: labels must match the Feed badges; use the shared label map for every value, with a readable fallback (`us_only` → "US only", `apac` → "APAC").
- **X4 — Data note, not UI:** "Turkey · 22" and "Türkiye · 42" are the same country. Normalize in the catalogue (country names → ISO code) in a separate catalogue fix; not part of 047.
- **X5 — Desktop layout:** the sheet opens as a narrow centered panel over the list. On desktop (≥ 768 px) use a right-side panel; on the phone keep the bottom sheet.

## Design v2 (canvas, version `1796499110-d507`)

- `R1-Filters` (v2): one compact list.
  - **Posted**: a segmented control (7 d · 14 d · 30 d · Any).
  - Each facet is a **row** showing its current selection ("Any", "Remote", "Switzerland, France"). Short facets (≤ 6 values: work mode, zone, company size, language, contract type) **expand in place** to chips with counts, one open at a time.
  - **Long facets** (country, sector, source, or any facet with > 8 values) open a **picker**.
  - "Monitored companies only" is a switch. Sticky footer: Clear all · "Show N jobs" (live count).
- `R1-Filters-Country`: the picker. Search field, **Selected** on top, **Most jobs** (top 5 by count), "Show all N", checkboxes with counts, Back · "Apply · n selected".
- Values with 0 matches are hidden unless selected. "Unknown" stays available (Principle IX).

**Decision needed from the PO:** approve v2 before Claude Code reworks T022.

## Implemented `6b857ae`, 2026-12-06
X1, X2 (zone counts now sum to 2,223 = Feed total; test added), X3, X5 done. X4 left for a catalogue fix. Awaiting the PO's visual check of v2 on the phone; that check counts as v2 approval.

## PO check of v2, 2026-12-06: **v2 rejected → v3 (open sections)**
PO: tapping a facet row shows its options at the bottom of the sheet, not under the row. Also seen in the screenshot: rows boxed like cards with no chevron or open state, "Done" in the header duplicates the footer, footer buttons small and unbalanced, "Monitored" is a checkbox.

The bug is a symptom: an accordion hides options behind a tap and adds state to get wrong. Common patterns for filtering long lists:
- **Open sections** (job boards' "All filters" panels, travel and rental sites): every section shows its options directly as chips/checkboxes; long lists show the top few plus "Show all". One tap per value, nothing hidden, a scrolling sheet with a sticky "Show N results" footer.
- **Drill-down** (fashion e-commerce apps): a list of facet rows, each opening a full sub-screen. Good for 15+ facets with long lists, but two extra taps per facet.
- **Accordion** (desktop sidebars of large retailers): works with a mouse, tedious on a phone, easy to get wrong (as here).

We have 9 facets, 5 of them short. **Decision: open sections**, keeping the drill-down picker only behind "All N" for long facets.

## Design v3 (canvas `R1-Filters`, version `1796589561-bd3d`)
- Full-height sheet on the phone, right panel on desktop. Header: ✕ · "Filters" (no Done).
- **Posted**: segmented control (Any · 7 d · 14 d · 30 d).
- **Every facet is a section, always open**: heading (+ count badge when something is selected), then chips with counts. Order: Posted, Work mode, Zone, Country, Company size, Sector, Language, Contract, Source, Monitored companies only (a switch).
- **Long facets** (> 8 values: country, sector, source): selected values + the top 4 by count as chips, then a link "All 52 ›" that opens the existing searchable picker (`R1-Filters-Country`).
- Chips **44 px** high (FR-015; the mockup draws 40 px, build at 44), 8 px gaps, check icon when selected.
- **Sticky footer**: "Clear all" text button left, "Show 96 jobs" primary right (live count).
- Zero-count values hidden unless selected; "Unknown" kept.

---
## Job page vs approved mockups, 2026-12-07 (PO: "looks like the Streamlit page")

The PO is right; I should have caught this in the US1/US2 reviews. `JobPage.tsx` stacks Streamlit-style sections ("Why this score", "My note", "Timeline", "Attributes", "Seen on", a fully expanded "Description", then an "Open in Streamlit" link). The approved design is the 046 `Job` board plus the 047 `R1-Job-tracked` board.

Fixes (J1–J8), in page order:
- **J1 Top bar:** back icon (←, 44 px) and "open original posting" icon (↗) in a 56 px bar; no text back-link.
- **J2 Header:** title (24 px, semibold); one meta line `Company · Location · posted 3 d ago` with the company as a link; then **one row of pills**: status pill (when not `new`), score badge, work mode, zone, size, contract. No separate "Attributes" section.
- **J3 Score card:** one card with the score badge and the reason text side by side (the mockup's "Strong match / Gap" layout when the reason has that shape). No "Why this score" heading.
- **J4 Seen on:** one small meta line with source links (`Seen on LinkedIn · Indeed`), not a section.
- **J5 For jobs you've acted on** (status not `new`): "My note" card (editable, from US4) and "Timeline" card, placed right after the score card, as in `R1-Job-tracked`.
- **J6 Description:** until the catalogue has structured sections (role / requirements / benefits), show the raw description **collapsed to ~8 lines** with "Show full description"; keep the markdown rendering. When structured sections arrive, they render as the mockup's collapsible sections.
- **J7 Action bar:** sticky at the bottom, with page content padded so nothing hides behind it; primary/secondary as in the mockup.
- **J8 Streamlit link:** move "Open in Streamlit" into the ⋯ menu of the action bar (or the top bar), not a page-body link.

Tokens and components only from the design system (`ScoreBadge`, `StatusPill`, `AttrPill`, cards = `surface` + `border` + 12 px radius, `accent-fg` for links). Same accessibility bar (Lighthouse 100, 44 px targets).

## PO check on prod, 2026-12-07 (flag on)
Clean overall. Two findings:
- **J9 — No feedback after a status change that stays on the page.** Un-archive (and any move that isn't archive/queue, e.g. Applied, Back to feed, Re-open) writes correctly, but the page doesn't update until a reload: same status pill, same action bar. After every successful status change: refetch the job and its `next-statuses`, update the pill, timeline and action bar in place, and show a short confirmation bar ("Moved back to the Feed", "Marked as applied · 4 Dec"). Vitest: after un-archive, the pill and the actions change without a reload.
- **J10 — Archived jobs are hard to find.** They're in Applications › Closed, mixed with rejected, withdrawn and expired, and nothing points there. Fix:
  - Closed tab gets filter chips: All · Archived · Rejected · Withdrawn · Expired (multi-status `GET /feed`, already supported).
  - The Undo bar after an archive reads "Archived · Undo" and, once it closes, nothing else is needed; but the job page of an archived job shows the status pill and "Un-archive" at the top.
  - The Feed stays "new jobs only"; no status filter there (keeps triage focused).
