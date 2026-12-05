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
