# 052 — Master CV mockups

**Approved by the PO on 2026-12-14**, canvas version `1797284369-84dc`
(Claude Design artifact `1540d1da-53f6-4594-bbf9-bc128a984376`, row "Spec 052 — Master CV").

| Board | Screen |
|---|---|
| `S052-MasterCV` | Master CV overview: version line + History link, title & profile, competencies, roles (Always / Optional), education, languages, interests, notes for the agent (collapsed), contact profile (read-only) |
| `S052-Edit-Text` | Edit title & profile (also used for the notes for the agent): field validation, save-conflict banner with "Reload latest version" |
| `S052-Edit-List` | Edit a list: drag to reorder, Edit, + Add; competencies capped at 10; reused for education (Always / If relevant), languages, interests |
| `S052-History` | Version list: date, source (App / CLI / Migration), one-line summary; restore marked "later" |
| `MasterCV-Role` | Role editor (approved earlier, unchanged) |

Changes made on the canvas before approval:
- Em dash validation error removed from the profile field on the canvas; **reversed after the cto review (B1)**: the em dash check applies on save. Build the field error as on the original `S052-Edit-Text` board (red border + plain-words message).
- Competencies list capped at 10 on the overview and the list editor (FR-005 updated).
- One base title kept (see Clarifications).

Sample text on the boards is placeholder, not the real master content.

Deviations accepted during implementation (evals T032, 2026-12-15):
- Lists are reordered with up/down buttons, not drag (keyboard and phone friendly; PO decision on the evals note).
- `+ Add` on Experience opens the role editor on an empty role ("Add role"), in "In every CV" by default; the server fills ids and applies the same validation (V2, option A).
- The role editor also edits dates and employer, which the board shows as part of the role header.

## Form-fix boards approved by the PO on 2026-12-15 (canvas version `1797358734-9cde`)
`S052F-List`, `S052F-Item`, `S052F-Competency`, `S052F-Education`, the rules sticky, and the updated `S052-MasterCV` (every competency group listed as its own row). The spaced-dash field error was removed from `S052F-Education` (PO: recommendation, not a rule). The em dash check stays.
