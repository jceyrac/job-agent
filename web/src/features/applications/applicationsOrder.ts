// Applications list: the preparation badge and the "Needs you first" order (spec 054, S054-Applications).
import { needsYouLabel } from "../application/preparation";

export interface Badge {
  status: string;
  step?: string | null;
  needs_you: boolean;
}

export interface BadgeView {
  text: string;
  detail: string | null;
  tone: "attention" | "active" | "done";
}

function rank(b: Badge | undefined): number {
  if (!b) return 3;
  if (b.needs_you) return 0;
  if (b.status === "queued" || b.status === "running") return 1;
  return b.status === "ready" ? 2 : 3;
}

// Stable: rows keep their own order inside a group.
export function orderByPreparation<T extends { id: string }>(rows: T[], badges: Record<string, Badge>): T[] {
  return rows
    .map((r, i) => ({ r, i, k: rank(badges[r.id]) }))
    .sort((a, b) => a.k - b.k || a.i - b.i)
    .map((x) => x.r);
}

export function badgeFor(b: Badge | undefined | null): BadgeView | null {
  if (!b) return null;
  if (b.needs_you) return { text: "Needs you", detail: needsYouLabel(b.status), tone: "attention" };
  if (b.status === "queued" || b.status === "running") return { text: "Preparing", detail: null, tone: "active" };
  if (b.status === "ready") return { text: "Ready", detail: null, tone: "done" };
  if (b.status === "failed") return { text: "Failed", detail: "Open to retry", tone: "attention" };
  return null;
}
