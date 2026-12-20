// Second line of an application row on the Sent tab (spec 058). Pure.
import { ymd } from "./trackingFilterModel";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function shortDate(iso: string | null | undefined, today: Date): string {
  if (!iso || !/^\d{4}-\d{2}-\d{2}/.test(iso)) return "";
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  const base = `${d} ${MONTHS[m - 1]}`;
  return y === today.getFullYear() ? base : `${base} ${y}`;
}

function daysAgo(iso: string, today: Date): number {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  const a = Date.UTC(y, m - 1, d);
  const t = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate());
  return Math.max(0, Math.round((t - a) / 86_400_000));
}

export function newsLine(
  r: { applied_at?: string | null; last_news_at?: string | null }, today: Date,
): string {
  const applied = r.applied_at ? shortDate(r.applied_at, today) : "";
  const news = r.last_news_at ?? null;
  let tail = "";
  if (news) {
    if (r.applied_at && news === r.applied_at) tail = "no news since";
    else {
      const n = daysAgo(news, today);
      tail = n === 0 ? "news today" : `news ${n} d ago`;
    }
  }
  if (applied && tail) return `Applied ${applied} · ${tail}`;
  if (applied) return `Applied ${applied}`;
  if (tail) return tail.charAt(0).toUpperCase() + tail.slice(1);
  return "No dates yet";
}

export { ymd };
