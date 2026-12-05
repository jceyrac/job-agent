---
name: job_agent — Quiet Cockpit
version: 0.2.0 (2026-12-03 — mockups approved, first version; Inter confirmed)
colors:
  bg: '#F8FAFC'
  surface: '#FFFFFF'
  surface-2: '#F1F5F9'
  border: '#E2E8F0'
  border-strong: '#CBD5E1'
  text: '#0F172A'
  text-2: '#475569'
  text-3: '#64748B'
  accent: '#4F46E5'
  accent-fg: '#4F46E5'
  accent-hover: '#4338CA'
  accent-soft: '#EEF2FF'
  accent-text: '#3730A3'
  danger: '#BE123C'
  score-hot-fg: '#9A3412'
  score-hot-bg: '#FFEDD5'
  score-solid-fg: '#92400E'
  score-solid-bg: '#FEF3C7'
  score-maybe-fg: '#475569'
  score-maybe-bg: '#F1F5F9'
  status-neutral-fg: '#475569'
  status-neutral-bg: '#F1F5F9'
  status-active-fg: '#3730A3'
  status-active-bg: '#EEF2FF'
  status-applied-fg: '#1D4ED8'
  status-applied-bg: '#DBEAFE'
  status-offer-fg: '#047857'
  status-offer-bg: '#D1FAE5'
  status-rejected-fg: '#BE123C'
  status-rejected-bg: '#FFE4E6'
typography:
  font: Inter (self-hosted, variable), fallback system-ui
  mono: JetBrains Mono (self-hosted) — dates and IDs only
  title-lg: 24px / 32px / 600 / -0.02em
  title-md: 20px / 28px / 600 / -0.015em
  title-sm: 16px / 24px / 600 / -0.01em
  body: 15px / 22px / 400
  body-sm: 13px / 18px / 400
  label: 13px / 16px / 500
  micro: 11px / 14px / 600 / +0.02em
rounded:
  sm: 6px
  md: 8px
  lg: 12px
  full: 9999px
spacing: 4px base — 4, 8, 12, 16, 24, 32, 48
---

# job_agent design system — "Quiet Cockpit"

> Source of truth while in draft: the Claude Design System artifact https://claude.ai/artifact/EQbaTnyf667r9FJzNt9gcL (tokens, components, previews). This file and `tokens.css` are the repo copies for Claude Code; re-sync them when the artifact changes.

One user, many decisions a day, often on a phone. The interface should feel like a calm instrument panel: **the score and the next action stand out, everything else steps back.**

## Principles
1. **One primary action per screen.** Feed card → Prepare. Job → Prepare. Application → Mark as applied. Everything else is secondary or behind a menu.
2. **Show only real data.** No estimated salary, confidence %, percentile or invented metric. Missing data is omitted, not guessed.
3. **Colour means something.** Neutral greys for structure; indigo only for the primary action and the current selection; warm colours only for score; status colours only on status pills.
4. **Thumb first.** Primary actions sit in a sticky bottom bar on mobile. Hit targets ≥ 44 px.
5. **The UI decides, the agent writes.** Targets, statuses and approvals are buttons; the agent only fills prose (constitution IV).

## Colour
- Canvas `bg`, cards `surface` with a 1 px `border`, no resting shadow.
- Text: `text` for titles and values, `text-2` for body, `text-3` for metadata. All pairs pass WCAG AA (≥ 4.5:1).
- Score badge: Hot 9–10 (flame icon), Solid 7–8 (star), Maybe 5–6 (eye), Unscored (outlined, "—"). Colour is never the only signal: icon + number always.
- Status pill: `neutral` (new, queued, withdrawn, archived, expired) · `active` (ready, interviewing) · `applied` · `offer` · `rejected`.
- Dark mode: same roles, values in `tokens.css` (`[data-theme="dark"]` and `prefers-color-scheme`).

## Typography
Inter for everything; numbers use tabular figures. Mono only for dates in tables and IDs. Body is 15 px on mobile (comfortable one-handed reading).

## Layout
- Mobile (< 768 px): single column, 16 px margins, bottom nav 64 px + safe area, sticky action bar on detail screens (bottom nav hidden there).
- Desktop (≥ 1024 px): 72 px left rail with icons + labels; list/detail split for Feed and Applications (list 400 px, detail fluid, max 960 px); sheets become right-side panels (440 px).

## Elevation
Level 0 canvas · Level 1 card (border) · Level 2 floating (sheet, menu, toast): `0 8px 24px -6px rgb(15 23 42 / .12)` · Backdrop `rgb(15 23 42 / .35)`.

## Shape
Cards 12 px · inputs and buttons 8 px · pills and badges full.

## Motion
150 ms for hover/press, 250 ms ease-out for sheets and list reordering, swipe follows the finger. Respect `prefers-reduced-motion` (no animation, instant state).

## Iconography
lucide (MIT), 20 px in UI, 16 px in pills, 1.75 stroke. One icon set only, bundled at build time.

## Components
See the Design System artifact (link at the top): ScoreBadge, StatusPill, AttrPill, Button, JobRow, BottomNav, ActionBar, RevisionCard, DecisionList. Each name is the React component name in `web/`.

## Voice
Short, plain English. Verbs on buttons ("Prepare", "Mark as applied", "Archive"). No marketing words ("intelligence", "executive", "radar", "engine").
