// View model for the version history (spec 052, US5, board S052-History).
import { shortDate } from "../../lib/format";
import { sourceLabel } from "./masterCvView";

export interface HistoryItem {
  version: number; created_at: string; author: string; summary: string; size_bytes?: number;
}

export function historyModel(items: HistoryItem[]) {
  const sorted = [...items].sort((a, b) => b.version - a.version);
  return sorted.map((it, i) => ({
    version: it.version,
    date: shortDate(it.created_at.slice(0, 10)),
    source: sourceLabel(it.author),
    summary: it.summary,
    current: i === 0,
    restore: { label: "Restore (later)", disabled: true as const },
  }));
}
