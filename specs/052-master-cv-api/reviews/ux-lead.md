# ux-lead — 052 T025 UX check, 2026-12-15: **FAIL — the overview does not follow the approved board**

Checked: the PO's staging screenshots (More › Master CV, dark, desktop width) against the approved board `S052-MasterCV` (canvas version `1797284369-84dc`). The PO: "the UI doesn't match the designs, there are no accordions, so the page is quite heavy."

The board is not an accordion page: it is an **index**. Each section is a card with a small uppercase header, and each item is **one summary row** (label, one-line hint, chip, chevron) that opens its editor. Full text only appears in the editors. The build renders the whole master inline (every bullet, every competency text, all education lines), which turns the overview into a long read-only CV.

## X1 — the overview must be a summary index, as on the board

| Section | Board | Build |
|---|---|---|
| Title & profile | one row: title + profile truncated to one line → text editor | full title and full profile |
| Competencies | header `COMPETENCIES · 7`; one row: first labels joined, "7 of 10 groups" → list editor | every label with full text |
| Experience | header `EXPERIENCE · 6 ROLES + 3 OPTIONAL` with `+ Add`; one row per role: "Title — Company", "N bullets + M if relevant", Always/Optional chip, chevron → role editor | every role with all bullets and per-bullet tags |
| More | one card, three rows: Education "3 + 1 optional", Languages "4", Interests "2" → list editor | full lists |
| Notes for the agent | one row with a one-line preview → text editor | collapsed toggle (acceptable, but use the row) |
| Contact | one muted line explaining the automatic Swiss/French profile | "Swiss contact details (read-only)" |

- Bullets and their Always/If relevant tags belong in the role editor only (`MasterCV-Role`).
- The whole row is the tap target (≥ 44 px, `min-height: 52px` on the board), not a small "Edit" link.

## X2 — missing elements from the board
- The intro line under the header: "The agent builds every CV from this content. It copies roles and bullets word for word, and only writes the title and profile for each job."
- The `History` link on the version line (planned for T029: render it now, disabled or hidden until then is fine; keep the layout).
- `+ Add` on the Experience header (behind `web_actions_enabled`).

## X3 — visual structure
- Sections as bordered cards with the small uppercase grey header, rows separated by a 1 px divider, as on the board and the other R1 screens (Quiet Cockpit tokens, light and dark).
- Check at phone width (390 px) first; the screenshots are desktop width, so also confirm a max content width on desktop as on the job page.

## Not a finding
- Version line content ("Version 1 · 15 Dec · Migration · Initial version") is right.
- The data is correct: counts match the source (6 roles + 3 optional, 7 of 10 competencies).

## Re-check on `eedc249`, 2026-12-15: **PASS** (PO: "It's working now")
- Overview rebuilt as the summary index (X1–X3). Placeholder rows for T026–T027 and the disabled History link are expected.
- SC-004 (bullet fix under 1 minute) was not timed explicitly; re-time it at T033 on staging.
- PO idea, **out of scope for 052**: a preview of what the CV renders from the master. Candidate follow-up: an HTML preview of the master as a generic CV (no LLM, from `to_legacy`), or, later, the rendered CV per application in R2.

## Next (original)
Rebuild the overview per X1–X3, update its component test (T016) to assert summary rows (no bullet text on the overview), redeploy staging, then repeat T025 at phone width in light and dark, including the role editor and the timed bullet fix (SC-004).

## T033 phone check, 2026-12-15: **FAIL — the list editors are open forms, not lists**
PO (screenshot of Languages): spacing and field sizes look wrong; check every Master CV form.

The built list editor shows every item as an open form (unstyled grey label box, a multi-line textarea for "B1", big ↑ ↓ Remove buttons under each item). The approved `S052-Edit-List` board showed rows with Edit but no item-edit state, which left the gap. New boards fill it (canvas row "Spec 052 — form fixes", for PO approval): `S052F-List`, `S052F-Item`, `S052F-Competency`, `S052F-Education`, plus a rules sticky.

X4 — rules for every Master CV editor (list, item, text, role, bullet):
- Lists show one row per item (label + one-line value, chip where relevant), never open forms. Tap a row → bottom sheet on phone (440 px side panel on desktop) editing that one item.
- Short values: 44 px single-line input. Long text only: textarea, 3 rows, grows with content. Never a fixed-height textarea for one word.
- Labels above fields, 13 px / 500 / text-2, 6 px to the field; 16 px between fields and between sections; 16 px screen margin; title-md screen title with 16 px below.
- Inputs: `bg` token inside the `surface` sheet (dark #0B1120 on #0F172A), 1 px `border-strong`, radius 8, accent focus ring; no browser-default styling anywhere (the grey label boxes).
- Reorder: compact ↑ ↓ icons at the row end (44 px hit area each), first ↑ and last ↓ disabled.
- Remove: danger text button bottom-left of the item sheet; never one big button per item.
- Sheet footer: Remove left, Done right (Done closes the sheet; the page's sticky bottom bar keeps Cancel / Save, full width on phone).
- Same rules for the text editor (title, profile, notes) and the role editor's bullet edit.
- Competencies (PO, 2026-12-15): the overview lists every competency group as its own row (label + one-line skills preview, max 10, + Add on the header); tapping a row opens that group in the item sheet (`S052F-Competency`). This replaces the single summary row on `S052-MasterCV`.
