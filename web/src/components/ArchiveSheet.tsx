import { useState } from "react";
import { ARCHIVE_REASONS, archiveState } from "../lib/archiveReason";

// The archive-reason bottom sheet, shared by the job page and the Feed (one rule, see archiveReason.ts).
export function ArchiveSheet({
  pending = false,
  onConfirm,
  onCancel,
}: {
  pending?: boolean;
  onConfirm: (notes: string) => void;
  onCancel: () => void;
}) {
  const [reason, setReason] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const s = archiveState(reason, note);
  return (
    <div className="sheet-backdrop" onClick={onCancel}>
      <div className="sheet" role="dialog" aria-label="Archive reason" onClick={(e) => e.stopPropagation()}>
        <p className="sheet__title">Why archive this job?</p>
        <div className="sheet__list">
          {ARCHIVE_REASONS.map((r) => (
            <button
              key={r}
              type="button"
              className={`sheet__option ${reason === r ? "active" : ""}`}
              onClick={() => setReason(r)}
              aria-pressed={reason === r}
            >
              {r}
            </button>
          ))}
        </div>
        {s.showNote && (
          <input
            className="reason-picker__note"
            aria-label="Note for Other"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Add a short note"
          />
        )}
        {s.hint && (
          <p className="sheet__hint" role="status">
            {s.hint}
          </p>
        )}
        <div className="sheet__actions">
          <button
            type="button"
            className="button-primary"
            disabled={!s.canArchive || pending}
            onClick={() => s.notes && onConfirm(s.notes)}
          >
            Archive
          </button>
          <button type="button" onClick={onCancel}>
            Cancel
          </button>
        </div>
      </div>
    </div>
  );
}
