import { useEffect, useState } from "react";
import { api, Transition, UndoPayload } from "../../lib/api";

const REASONS = [
  "Not a PM role",
  "Location / remote",
  "Seniority",
  "Company",
  "Already seen",
  "Other",
];

// The job-page action bar (I3/I4/I7). Renders `GET /next-statuses` verbatim but
// hides `requires_date` transitions until the date sheet lands (T019). "To
// prepare" is primary, Archive opens a bottom sheet with a single-choice reason.
export function ActionBar({
  jobId,
  onChanged,
}: {
  jobId: string;
  onChanged: (status: string, undo: UndoPayload | null) => void;
}) {
  const [transitions, setTransitions] = useState<Transition[] | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [reason, setReason] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .nextStatuses(jobId)
      .then((r) => setTransitions(r.allowed))
      .catch(() => setTransitions([]));
  }, [jobId]);

  async function act(status: string, notes?: string) {
    setPending(true);
    setError(null);
    try {
      const r = await api.setStatus(jobId, status, undefined, notes);
      onChanged(status, r.undo);
      setSheetOpen(false);
      setReason(null);
      setNote("");
    } catch {
      setError("Couldn't save — try again.");
    } finally {
      setPending(false);
    }
  }

  if (transitions === null) return null;

  // I3: hide `requires_date` transitions (no date sheet yet); decide archive
  // from `requires_reason`, not the status name (Principle IV).
  const visible = transitions.filter((t) => !t.requires_date);
  if (visible.length === 0) return null;

  const archive = visible.find((t) => t.requires_reason);
  const plain = visible.filter((t) => !t.requires_reason);
  const primary = plain.find((t) => t.status === "queued");
  const others = plain.filter((t) => t !== primary);

  return (
    <div className="action-bar">
      {error && (
        <p className="action-bar__error" role="status">
          {error}
        </p>
      )}
      <div className="action-bar__buttons">
        {primary && (
          <button
            type="button"
            className="button-primary"
            disabled={pending}
            onClick={() => act(primary.status)}
          >
            {primary.label}
          </button>
        )}
        {archive && (
          <button type="button" disabled={pending} onClick={() => setSheetOpen(true)}>
            {archive.label}
          </button>
        )}
        {others.map((t) => (
          <button key={t.status} type="button" disabled={pending} onClick={() => act(t.status)}>
            {t.label}
          </button>
        ))}
      </div>

      {sheetOpen && (
        <div className="sheet-backdrop" onClick={() => setSheetOpen(false)}>
          <div className="sheet" role="dialog" aria-label="Archive reason" onClick={(e) => e.stopPropagation()}>
            <p className="sheet__title">Why archive this job?</p>
            <div className="sheet__list">
              {REASONS.map((r) => (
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
            <input
              className="reason-picker__note"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Optional note"
            />
            <div className="sheet__actions">
              <button
                type="button"
                className="button-primary"
                disabled={!reason || pending}
                onClick={() => act("archived", reason + (note ? ` — ${note}` : ""))}
              >
                Archive
              </button>
              <button type="button" onClick={() => setSheetOpen(false)}>
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
