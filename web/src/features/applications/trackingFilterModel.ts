// Applications › Sent filter state and its query string (spec 058, board S058-Filters). Pure.
// Dates are device-local calendar dates (YYYY-MM-DD), like the rest of the app.

export type AppliedPreset = "any" | "this_month" | "last_month" | "last_3_months" | "month" | "custom";

export interface TrackingFilter {
  statuses: string[];                       // empty = the three open statuses (server default)
  appliedPreset: AppliedPreset;
  month: string;                            // "YYYY-MM", month preset only
  from: string;                             // custom range only
  to: string;
  lastNewsOlderThan: 14 | 30 | 60 | null;   // days
}

export const EMPTY_TRACKING: TrackingFilter = {
  statuses: [], appliedPreset: "any", month: "", from: "", to: "", lastNewsOlderThan: null,
};

export const TRACKING_STATUSES: { value: string; label: string }[] = [
  { value: "applied", label: "Applied" },
  { value: "interviewing", label: "Interviewing" },
  { value: "offer", label: "Offer" },
];

export const APPLIED_PRESETS: { value: AppliedPreset; label: string }[] = [
  { value: "any", label: "Any" },
  { value: "this_month", label: "This month" },
  { value: "last_month", label: "Last month" },
  { value: "last_3_months", label: "Last 3 months" },
  { value: "month", label: "Month" },
  { value: "custom", label: "Custom" },
];

// What the sheet offers: a month picker as the main choice, Any, or a custom range (PO E2).
export const SHEET_PRESETS = APPLIED_PRESETS.filter((p) => ["any", "month", "custom"].includes(p.value));

export const NEWS_AGES: { value: 14 | 30 | 60 | null; label: string }[] = [
  { value: null, label: "Any" },
  { value: 14, label: "Older than 14 d" },
  { value: 30, label: "Older than 30 d" },
  { value: 60, label: "Older than 60 d" },
];

const ISO = /^\d{4}-\d{2}-\d{2}$/;

export function ymd(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function daysBack(today: Date, n: number): Date {
  return new Date(today.getFullYear(), today.getMonth(), today.getDate() - n);
}

// Same day-of-month three months back, clamped to that month's last day.
function monthsBack(today: Date, n: number): Date {
  const first = new Date(today.getFullYear(), today.getMonth() - n, 1);
  const last = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate();
  return new Date(first.getFullYear(), first.getMonth(), Math.min(today.getDate(), last));
}

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
  "October", "November", "December"];

export function currentMonth(today: Date): string {
  return ymd(today).slice(0, 7);
}

export function monthLabel(ym: string): string {
  const [y, m] = ym.split("-").map(Number);
  return `${MONTHS[m - 1]} ${y}`;
}

export function shiftMonth(ym: string, delta: number): string {
  const [y, m] = ym.split("-").map(Number);
  return ymd(new Date(y, m - 1 + delta, 1)).slice(0, 7);
}

export function monthRange(ym: string): { from: string; to: string } {
  const [y, m] = ym.split("-").map(Number);
  return { from: ymd(new Date(y, m - 1, 1)), to: ymd(new Date(y, m, 0)) };
}

export function rangeError(f: TrackingFilter): string | null {
  if (f.appliedPreset !== "custom") return null;
  return ISO.test(f.from) && ISO.test(f.to) && f.from > f.to
    ? "The start date is after the end date. Swap them or pick another range." : null;
}

// The three open statuses are what an empty list means; the sheet shows them as selected.
export function effectiveStatuses(f: TrackingFilter): string[] {
  return f.statuses.length ? f.statuses : TRACKING_STATUSES.map((s) => s.value);
}

export function toggleStatus(f: TrackingFilter, v: string): TrackingFilter {
  const cur = effectiveStatuses(f);
  const next = cur.includes(v) ? cur.filter((s) => s !== v) : TRACKING_STATUSES.map((s) => s.value).filter((s) => s === v || cur.includes(s));
  if (next.length === 0) return f;                                   // never none
  return { ...f, statuses: next.length === TRACKING_STATUSES.length ? [] : next };
}

export function appliedRange(f: TrackingFilter, today: Date): { from?: string; to?: string } {
  switch (f.appliedPreset) {
    case "this_month":
      return { from: ymd(new Date(today.getFullYear(), today.getMonth(), 1)), to: ymd(today) };
    case "last_month":
      return {
        from: ymd(new Date(today.getFullYear(), today.getMonth() - 1, 1)),
        to: ymd(new Date(today.getFullYear(), today.getMonth(), 0)),
      };
    case "last_3_months":
      return { from: ymd(monthsBack(today, 3)), to: ymd(today) };
    case "month":
      return ISO.test(`${f.month}-01`) ? monthRange(f.month) : {};
    case "custom": {
      const out: { from?: string; to?: string } = {};
      if (ISO.test(f.from)) out.from = f.from;
      if (ISO.test(f.to)) out.to = f.to;
      return out;
    }
    default:
      return {};
  }
}

export function lastNewsBefore(f: TrackingFilter, today: Date): string | undefined {
  return f.lastNewsOlderThan == null ? undefined : ymd(daysBack(today, f.lastNewsOlderThan));
}

export function trackingQuery(f: TrackingFilter, today: Date): string {
  const p = new URLSearchParams();
  for (const s of f.statuses) p.append("status", s);
  const r = appliedRange(f, today);
  if (r.from) p.set("applied_from", r.from);
  if (r.to) p.set("applied_to", r.to);
  const before = lastNewsBefore(f, today);
  if (before) p.set("last_news_before", before);
  p.set("sort", "last_news");
  return p.toString();
}

export interface Chip { key: string; label: string }

function presetLabel(f: TrackingFilter): string {
  if (f.appliedPreset === "month") return f.month ? `Applied ${monthLabel(f.month)}` : "";
  if (f.appliedPreset === "custom") {
    const { from, to } = appliedRange(f, new Date());
    return from && to ? `Applied ${from} to ${to}` : from ? `Applied from ${from}` : to ? `Applied until ${to}` : "";
  }
  const p = APPLIED_PRESETS.find((x) => x.value === f.appliedPreset);
  return p ? `Applied ${p.label.toLowerCase()}` : "";
}

export function chips(f: TrackingFilter, today: Date): Chip[] {
  const out: Chip[] = [];
  if (f.statuses.length) {
    out.push({ key: "status", label: f.statuses.map((s) => TRACKING_STATUSES.find((x) => x.value === s)?.label ?? s).join(", ") });
  }
  if (f.appliedPreset !== "any" && Object.keys(appliedRange(f, today)).length) {
    out.push({ key: "applied", label: presetLabel(f) });
  }
  if (f.lastNewsOlderThan != null) out.push({ key: "news", label: `No news for ${f.lastNewsOlderThan}+ days` });
  return out;
}

export function activeCount(f: TrackingFilter): number {
  return chips(f, new Date()).length;
}

export function clearChip(f: TrackingFilter, key: string): TrackingFilter {
  if (key === "status") return { ...f, statuses: [] };
  if (key === "applied") return { ...f, appliedPreset: "any", month: "", from: "", to: "" };
  if (key === "news") return { ...f, lastNewsOlderThan: null };
  return f;
}
