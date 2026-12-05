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

// The job-page action bar: renders `GET /next-statuses` verbatim (FR-005). Archive
// opens the reason picker; "To prepare" is one tap. Disables while pending (F2).
export function ActionBar({
  jobId,
  onChanged,
}: {
  jobId: string;
  onChanged: (status: string, undo: UndoPayload | null) => void;
}) {
  const [transitions, setTransitions] = useState<Transition[] | null>(null);
  const [archiving, setArchiving] = useState(false);
  const [reason, setReason] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [pending, setPending] = useState(false);

  useEffect(() => {
    api
      .nextStatuses(jobId)
      .then((r) => setTransitions(r.allowed))
      .catch(() => setTransitions([]));
  }, [jobId]);

  async function act(status: string, notes?: string) {
    setPending(true);
    try {
      const r = await api.setStatus(jobId, status, undefined, notes);
      onChanged(status, r.undo);
      setArchiving(false);
      setReason(null);
      setNote("");
    } finally {
      setPending(false);
    }
  }

  if (transitions === null) return null;
  if (transitions.length === 0) return null;

  const archive = transitions.find((t) => t.status === "archived");
  const plain = transitions.filter((t) => t.status !== "archived");

  return (
    <div className="action-bar">
      {archiving && archive ? (
        <div className="reason-picker">
          <p className="reason-picker__title">Why archive this job?</p>
          <div className="reason-picker__chips">
            {REASONS.map((r) => (
              <button
                key={r}
                type="button"
                className={`chip ${reason === r ? "active" : ""}`}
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
          <div className="reason-picker__actions">
            <button
              type="button"
              className="button-primary"
              disabled={!reason || pending}
              onClick={() => act("archived", reason + (note ? ` — ${note}` : ""))}
            >
              Archive
            </button>
            <button type="button" onClick={() => setArchiving(false)}>
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <div className="action-bar__buttons">
          {archive && (
            <button
              type="button"
              className="button-primary"
              disabled={pending}
              onClick={() => setArchiving(true)}
            >
              Archive
            </button>
          )}
          {plain.map((t) => (
            <button
              key={t.status}
              type="button"
              disabled={pending}
              onClick={() => act(t.status)}
            >
              {t.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
