import { UndoPayload } from "../../lib/api";
import { shortDate } from "../../lib/format";

/** The short confirmation bar text for a status change (J9). */
export function statusConfirmation(status: string, occurredAt?: string): string {
  const base: Record<string, string> = {
    new: "Moved back to the Feed",
    ready: "Marked as ready",
    applied: "Marked as applied",
    interviewing: "Marked as interviewing",
    offer: "Marked as offer",
    rejected: "Marked as rejected",
    withdrawn: "Marked as withdrawn",
    expired: "Marked as expired",
  };
  const msg = base[status] ?? "Updated";
  return occurredAt ? `${msg} · ${shortDate(occurredAt)}` : msg;
}

export type StatusChangeOutcome =
  | { kind: "navigate"; message: string; undo: UndoPayload }
  | { kind: "refresh"; confirmation: string };

/**
 * What a successful status change should do (J9). Archive/queue return an undo
 * payload and navigate to the Feed (its undo bar); every other move stays on the
 * page and refreshes in place with a confirmation.
 */
export function statusChangeOutcome(
  status: string,
  undo: UndoPayload | null,
  occurredAt?: string,
): StatusChangeOutcome {
  if (undo) {
    const message =
      status === "archived" ? "Archived" : status === "queued" ? "To prepare" : status;
    return { kind: "navigate", message, undo };
  }
  return { kind: "refresh", confirmation: statusConfirmation(status, occurredAt) };
}
