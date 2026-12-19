# Spec 055 mockups — Appearance setting

**Status**: APPROVED by the PO on 2026-12-19 ("ok looks good"), canvas row "Spec 055 — Appearance setting".
Source canvas: job_agent design canvas (Claude Design), boards exported here as sources for implementation.

| Board | Shows |
|---|---|
| `S055-More.dc.html` | More: new **Appearance** row right under Master CV, current choice shown as the row value ("System"). Light theme. |
| `S055-Appearance.dc.html` | Appearance page, light theme: System selected, keyboard focus ring on the Light row. |
| `S055-Appearance-Dark.dc.html` | Appearance page, dark theme: Dark selected. |

## Rules (part of the approval)

- Three choices in one radio group with a visible legend: System (default), Light, Dark. Each row: radio, icon (monitor / sun / moon), title, one help line ("Follow this device's setting", "Always light", "Always dark").
- Applies at once, no reload, no Save button. System follows the device.
- Saved on this device only; the page says so under the group. Nothing is sent to the server.
- Selected state = filled radio + bold label + check icon on the right, never colour alone.
- Rows 64 px (≥ 44 px target); the whole row is the label; arrow keys move between options; the focus ring is drawn on the row (the native input may be visually hidden but stays focusable).
- More shows the current choice as the row value.
- Tokens only, no new colours. The boards use the Quiet Cockpit token values; the build uses `tokens.css` variables.
- Sample counts on More ("6 roles, 3 optional", pipeline numbers) are placeholders.
