---
feature: 046-web-foundation
agent: pm-twin
stage: specify
verdict: approve
confidence: medium
skills_used: [team-protocol, speckit-specify (non-goals), speckit-checklist]
---
## Summary
Agree with the ux-lead cut list. It maps to the PRD non-goals and to how Jean Claude decides (durable over flashy, fewest tokens, deterministic structure). Two pushbacks below where the cuts may go too far.

## Findings
**should-fix**
- **Keep the "contact profile used" line in the workspace** (read-only). It's the only visible proof that spec 038's Swiss/French rule applied. ux-lead already keeps it; make it explicit in R2 acceptance criteria.
- **Don't cut the Reports month picker's "missing application date" warning** — it's what makes the applications report trustworthy. Kept ✓.

**pushback**
- **Manual "Track job" may be wanted** [PROPOSED — PO to confirm]: jobs found by email or referral never reach the scrapers today. If Jean Claude adds jobs by hand more than once a month, it earns a small spec later (`POST /v1/jobs` exists). Not in R1/R2 either way.
- **Direct text edit of the CV** [PROPOSED — PO to confirm]: a one-word fix through the agent costs a task and tokens. A tiny "edit this line" may be cheaper than chat. Deferred, not cut, until R3 usage shows the need.

## Non-goals to copy into R1/R2 specs
Invented metrics (salary, equity, funding, confidence %, ATS score, match delta) · auto-prepare · tone presets · command palette · notifications centre · bookmarks · manual job tracking (deferred) · any browser call outside `/v1`.

## Needs PO decision
See ux-lead table (typeface, Track job, direct edit, command palette).

## Hand-offs
none
