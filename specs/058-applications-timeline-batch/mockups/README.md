# Spec 058 mockups — Applications part 2: timeline + batch update

**Status**: APPROVED by the PO on 2026-12-20 ("ok let's go for this"), after he replaced the dedicated "Monthly update" screen with filters + select mode on Applications › Sent.
Source: job_agent design canvas (Claude Design), row "Spec 058". Boards exported here as sources for implementation.

| Board | Shows |
|---|---|
| `S058-Applications.dc.html` | Applications › Sent: Filter button (active count), Select link, active filters as removable chips, filtered list (light). |
| `S058-Filters.dc.html` | Filter sheet: Status (Applied, Interviewing, Offer), Applied date (This month, Last month, Last 3 months, Custom From/To), Last news (Any, older than 14/30/60 d); Clear / Show N (dark). |
| `S058-Update.dc.html` | Select mode: tick boxes, "Select all N", bottom bar "3 selected · Update…" (light). |
| `S058-Update-Sheet.dc.html` | "Update 3 applications" sheet: one outcome for the selection (Interviewing, Offer, Rejected, No reply, Withdrawn, No change), required "Date for all", per-row date override (dark). |
| `S058-Update-Done.dc.html` | After the update: updated rows stay visible with a check, one Undo for the whole batch (light). |
| `S058-Timeline.dc.html` | Application detail: editable timeline (tap an event to edit date/notes or delete), "Add past event", bottom bar Change status / Log interview (light). |
| `S058-Event-Sheet.dc.html` | Add past event / Log interview: what happened, interview type (phone/video/on-site), round, required date, notes; edit = same sheet + Delete (dark). |
| `S058-Desktop-Update.dc.html` | Desktop: filtered table with tick boxes and per-row date, side panel with the same outcomes (1280×800, light). |

## Rules (part of the approval)

- No dedicated monthly screen: the batch update is Filter + Select on Applications › Sent, the same filter-sheet pattern as the Feed.
- Dates are required and never prefilled from the click (backdating is the normal case).
- "No reply" closes the application as Rejected with the reason "no reply".
- "No change" records that the PO checked the application (it leaves the "no news" filter until the next period) and changes nothing else.
- One Undo reverts the whole batch.
- A single application can always be updated from its detail page (Change status, Log interview, Add past event, edit or delete an event).
- Interviews carry a type (phone, video, on-site) and a round. Links to people wait for Network (R4).
- Phone first; on desktop the same screen becomes a table with a side panel.
- Tokens only; 44 px targets; selected state never by colour alone. Sample jobs and companies are placeholders.
