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

function todayISO(): string {
  return localDateISO(new Date());
}

// The device-local date (D1): `toISOString()` is UTC, so between midnight and
// 01:00 local (02:00 in summer) it would be yesterday in Lausanne.
export function localDateISO(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

// The job-page action bar. Renders `GET /next-statuses` verbatim (FR-005).
// "To prepare" is primary; lifecycle moves open a date sheet (T019); Archive
// opens a bottom sheet with a single-choice reason (I7).
export function ActionBar({
  jobId,
  onChanged,
}: {
  jobId: string;
  onChanged: (status: string, undo: UndoPayload | null, occurredAt?: string) => void;
}) {
  const [transitions, setTransitions] = useState<Transition[] | null>(null);
  const [archiveSheet, setArchiveSheet] = useState(false);
  const [reason, setReason] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [dateTransition, setDateTransition] = useState<Transition | null>(null);
  const [date, setDate] = useState(todayISO());
  const [dateNote, setDateNote] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .nextStatuses(jobId)
      .then((r) => setTransitions(r.allowed))
      .catch(() => setTransitions([]));
  }, [jobId]);

  async function act(status: string, occurredAt?: string, notes?: string) {
    setPending(true);
    setError(null);
    try {
      const r = await api.setStatus(jobId, status, occurredAt, notes);
      onChanged(status, r.undo, occurredAt);
      setArchiveSheet(false);
      setReason(null);
      setNote("");
      setDateTransition(null);
      setDateNote("");
    } catch {
      setError("Couldn't save — try again.");
    } finally {
      setPending(false);
    }
  }

  if (transitions === null) return null;
  if (transitions.length === 0) return null;

  const archive = transitions.find((t) => t.requires_reason);
  const dated = transitions.filter((t) => t.requires_date);
  const plain = transitions.filter((t) => !t.requires_reason && !t.requires_date);
  const primary = plain.find((t) => t.status === "queued");
  const plainOthers = plain.filter((t) => t !== primary);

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
        {dated.map((t) => (
          <button
            key={t.status}
            type="button"
            disabled={pending}
            onClick={() => {
              setDate(todayISO());
              setDateNote("");
              setDateTransition(t);
            }}
          >
            {t.label}
          </button>
        ))}
        {archive && (
          <button type="button" disabled={pending} onClick={() => setArchiveSheet(true)}>
            {archive.label}
          </button>
        )}
        {plainOthers.map((t) => (
          <button key={t.status} type="button" disabled={pending} onClick={() => act(t.status)}>
            {t.label}
          </button>
        ))}
      </div>

      {archiveSheet && (
        <div className="sheet-backdrop" onClick={() => setArchiveSheet(false)}>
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
                onClick={() => act("archived", undefined, reason + (note ? ` — ${note}` : ""))}
              >
                Archive
              </button>
              <button type="button" onClick={() => setArchiveSheet(false)}>
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}

      {dateTransition && (
        <div className="sheet-backdrop" onClick={() => setDateTransition(null)}>
          <div className="sheet" role="dialog" aria-label="Date" onClick={(e) => e.stopPropagation()}>
            <p className="sheet__title">{dateTransition.label}</p>
            <input
              type="date"
              className="reason-picker__note"
              value={date}
              max={todayISO()}
              onChange={(e) => setDate(e.target.value)}
            />
            {(dateTransition.status === "rejected" || dateTransition.status === "withdrawn") && (
              <input
                className="reason-picker__note"
                value={dateNote}
                onChange={(e) => setDateNote(e.target.value)}
                placeholder="Optional note"
              />
            )}
            <div className="sheet__actions">
              <button
                type="button"
                className="button-primary"
                disabled={!date || pending}
                onClick={() => act(dateTransition.status, date, dateNote || undefined)}
              >
                {dateTransition.label}
              </button>
              <button type="button" onClick={() => setDateTransition(null)}>
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
