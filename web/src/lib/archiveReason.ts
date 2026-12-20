export const ARCHIVE_REASONS = [
  "Not a PM role",
  "Location / remote",
  "Seniority",
  "Company",
  "Already seen",
  "Other",
];

export interface ArchiveState {
  showNote: boolean;
  canArchive: boolean;
  hint: string | null;
  notes: string | null; // what is stored (the server requires a note to archive)
}

/**
 * PO rule: a specific reason alone enables Archive (no note). The note field appears
 * only for "Other", where it is required. Stored: the reason, or "Other: <note>".
 */
export function archiveState(reason: string | null, note: string): ArchiveState {
  if (!reason) return { showNote: false, canArchive: false, hint: "Choose a reason", notes: null };
  if (reason !== "Other") return { showNote: false, canArchive: true, hint: null, notes: reason };
  const n = note.trim();
  if (!n) return { showNote: true, canArchive: false, hint: "Add a short note for Other", notes: null };
  return { showNote: true, canArchive: true, hint: null, notes: `Other: ${n}` };
}
