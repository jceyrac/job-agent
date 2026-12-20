// Applications list: the preparation badge and the "Needs you first" order (spec 054, S054-Applications).
import { needsYouLabel } from "../application/preparation";

export interface Badge {
  status: string;
  step?: string | null;
  needs_you: boolean;
  missing?: number;
  updated_at?: string | null;
}

export interface BadgeView {
  text: string;
  detail: string | null;
  tone: "attention" | "active" | "done";
  line: string;   // the row's second-line ending, e.g. "CV to approve" (board S054-Applications)
}

const STEP_TEXT: Record<string, string> = {
  started: "starting", analysing: "analysing the job", writing: "writing the CV",
  rendering: "rendering the PDF", approval: "waiting for approval",
};

export function sinceText(iso: string | null | undefined, now: number = Date.now()): string {
  const t = Date.parse(iso ?? "");
  if (Number.isNaN(t)) return "";
  const d = Math.floor((now - t) / 86_400_000);
  return d <= 0 ? "today" : `${d} d ago`;
}

export function rowDetail(b: Badge, now: number = Date.now()): string {
  if (b.status === "needs_you") {
    const n = b.missing ?? 0;
    return n > 0 ? `${n} detail${n === 1 ? "" : "s"} missing` : "details missing";
  }
  if (b.status === "awaiting_approval") return "CV to approve";
  if (b.status === "queued") return "waiting to start";
  if (b.status === "running") return STEP_TEXT[b.step ?? "started"] ?? "preparing";
  if (b.status === "ready") return `approved ${sinceText(b.updated_at, now)}`.trim();
  if (b.status === "failed") return "failed, open to retry";
  return "";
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

export function badgeFor(b: Badge | undefined | null, now: number = Date.now()): BadgeView | null {
  if (!b) return null;
  const line = rowDetail(b, now);
  if (b.needs_you) return { text: "Needs you", detail: needsYouLabel(b.status), tone: "attention", line };
  if (b.status === "queued" || b.status === "running") return { text: "Preparing", detail: null, tone: "active", line };
  if (b.status === "ready") return { text: "Ready", detail: null, tone: "done", line };
  if (b.status === "failed") return { text: "Failed", detail: "Open to retry", tone: "attention", line };
  return null;
}

// Applications tabs (spec 058 C5): "In process" folds into Sent; To prepare and Closed are unchanged.
export const BUCKETS = [
  { key: "prepare", label: "To prepare", statuses: ["queued", "ready"] },
  { key: "sent", label: "Sent", statuses: ["applied", "interviewing", "offer"] },
  { key: "closed", label: "Closed", statuses: ["rejected", "withdrawn", "archived", "expired"] },
];
